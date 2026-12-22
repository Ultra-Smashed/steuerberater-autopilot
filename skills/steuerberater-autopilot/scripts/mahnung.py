#!/usr/bin/env python3
"""Steuerberater-Autopilot: offene eigene Rechnungen und Mahnstufen. Verschickt nichts.

  offen                              unbezahlte eigene Rechnungen mit Fälligkeit und nächstem Schritt
  zinsen BELEG-ID --ab T [--bis T] --kunde firma|privat
                                     gesetzliche Verzugszinsen rechnen. --ab ist der erste Tag im Verzug
  gesendet BELEG-ID STUFE [DATUM]    merken, dass der Mensch Stufe 1, 2 oder 3 verschickt hat
  ruhen BELEG-ID GRUND               nicht mahnen (Absprache, Streit, Ratenzahlung). GRUND „aufheben“ beendet das
"""
import json
import sys
from datetime import date, timedelta

import abgleich as ab
import gemeinsam as g
import kontierung as k

STUFEN = {1: "Zahlungserinnerung", 2: "Mahnung", 3: "letzte Mahnung"}
ABSTAND = {1: 3, 2: 10, 3: 10}      # Tage nach Fälligkeit bzw. nach der letzten Stufe


def stand(w, heute):
    e, liste, belege = g.einstellungen(w), g.anbieter(), g.laden(w / "belege.json", [])
    ums, _ = ab.umsaetze(w)
    erg, frei = ab.abgleichen(ums, belege, g.laden(w / "entscheidungen.json", {}), liste, ab.gesperrt(w))
    merk = g.laden(w / "mahnungen.json", {})
    bank = {}
    for u in ums:
        if "typ" not in u:
            bank.setdefault(u["konto"], []).append(u["datum"])
    # Bei mehreren Konten zählt das mit dem ältesten Stand
    bis = min((max(t) for t in bank.values()), default="")
    von = max((min(t) for t in bank.values()), default="")
    unklar = {}
    for u in ums:
        s = erg[u["id"]]
        for bid in s["belege"] if s["status"] == "pruefen" else []:
            unklar[bid] = s["grund"]
    eing = [u for u in ums if u["betrag_cent"] > 0 and erg[u["id"]]["status"] in ("fehlt", "sammel")]
    aus = [b for b in belege if b["art"] == "ausgang"]
    out = []
    for b in aus:
        if b["brutto_cent"] <= 0 or not (b in frei or b["id"] in unklar):
            continue
        faellig = g.datum(b.get("faellig")) or g.datum(b["datum"]) + timedelta(days=e["zahlungsziel_tage"])
        x = merk.get(b["id"], {})
        stufe = max(map(int, x.get("stufen", {})), default=0)
        halt = []
        kd = k.schluessel(b["lieferant"], liste)
        if b["id"] in unklar:
            halt.append(f"wahrscheinlich bezahlt, Zuordnung prüfen: {unklar[b['id']]}")
        for u in eing:
            if u["datum"] >= b["datum"] and g.woerter(f"{u['name']} {u['zweck']}") & g.woerter(b["lieferant"]):
                halt.append(f"Zahlungseingang {g.eur(u['betrag_cent'], u['waehrung'])} am {g.tag(g.datum(u['datum']))} ohne Zuordnung, Teilzahlung?")
        if any(c["brutto_cent"] < 0 and c["datum"] >= b["datum"] and k.schluessel(c["lieferant"], liste) == kd for c in aus):
            halt.append("Gutschrift an diesen Kunden vorhanden, verrechnen?")
        if von and b["datum"] < von:
            halt.append(f"Bank-Export beginnt erst am {g.tag(g.datum(von))}, ältere Zahlungen sind nicht sichtbar")
        if x.get("ruht"):
            halt.append("ruht: " + x["ruht"])
        naechste = stufe + 1 if stufe < 3 else None
        ab_tag = (g.datum(x["stufen"][str(stufe)]) if stufe else faellig) + timedelta(days=ABSTAND.get(naechste, 0))
        out.append({"id": b["id"], "kunde": b["lieferant"], "nummer": b["nummer"], "datum": b["datum"], "betrag": g.eur(b["brutto_cent"], b["waehrung"]),
                    "faellig": faellig.isoformat(), "faellig_angenommen": not b.get("faellig"), "tage_ueberfaellig": max(0, (heute - faellig).days),
                    "letzte_stufe": STUFEN.get(stufe, ""), "vorher_klaeren": halt,
                    "naechster_schritt": "" if heute < ab_tag or halt else STUFEN[naechste] if naechste else "Inkasso, Mahnbescheid oder Anwalt: selbst entscheiden"})
    alt = (heute - g.datum(bis)).days if bis else None
    return {"kontostand_bis": bis, "kontostand_aktuell": alt is not None and alt <= 3, "offen": sorted(out, key=lambda x: x["faellig"])}


def cmd_offen(_):
    s = stand(g.ordner(), date.today())
    if not s["kontostand_aktuell"]:
        s["warnung"] = "Bank-Export fehlt oder ist älter als 3 Tage. Erst neu exportieren, dann mahnen."
        for x in s["offen"]:
            x["naechster_schritt"] = ""
    print(json.dumps(s, ensure_ascii=False, indent=2))


def zinsen(cent, von, bis, kunde):
    """Verzugszinsen taggenau (Tage/365, Schaltjahr 366). Gibt (Cent, Rechenweg) zurück."""
    v = k.WERTE["verzug"]
    summe, weg, tag = 0.0, [], von
    while tag <= bis:
        halb = f"{tag.year}-{'01' if tag.month < 7 else '07'}-01"
        if halb not in v["basiszins_prozent"]:
            g.ende(f"Basiszinssatz ab {g.tag(g.datum(halb))} fehlt in daten/steuerwerte.json. Bei der Bundesbank nachsehen und ergänzen.")
        schluss = min(bis, date(tag.year, 6, 30) if tag.month < 7 else date(tag.year, 12, 31))
        satz, tage = v["basiszins_prozent"][halb] + v["aufschlag_" + kunde], (schluss - tag).days + 1
        jahr = (date(tag.year + 1, 1, 1) - date(tag.year, 1, 1)).days
        summe += cent * satz / 100 * tage / jahr
        weg.append(f"{g.tag(tag)} bis {g.tag(schluss)}: {tage} Tage zu " + f"{satz:.2f}".replace(".", ",") + " %")
        tag = schluss + timedelta(days=1)
    return round(summe), weg


def rechnung(w, bid):
    b = next((b for b in g.laden(w / "belege.json", []) if b["id"] == bid and b["art"] == "ausgang"), None)
    return b or g.ende(f"{bid} ist keine eigene Rechnung.")


def cmd_zinsen(args):
    frei, o = g.optionen(args, ("ab", "bis", "kunde"))
    if len(frei) != 1 or o.get("kunde") not in ("firma", "privat") or not g.datum(o.get("ab")):
        g.ende("Aufruf: zinsen BELEG-ID --ab JJJJ-MM-TT [--bis JJJJ-MM-TT] --kunde firma|privat")
    b, von, bis = rechnung(g.ordner(), frei[0]), g.datum(o["ab"]), g.datum(o.get("bis")) or date.today()
    if bis < von:
        g.ende("--bis liegt vor --ab.")
    c, weg = zinsen(b["brutto_cent"], von, bis, o["kunde"])
    r = {"rechnung": b["nummer"], "zinsen": g.eur(c, b["waehrung"]), "rechenweg": weg}
    if o["kunde"] == "firma":
        r["pauschale"] = f"{g.eur(k.WERTE['verzug']['pauschale_firma_cent'])} (§ 288 Abs. 5 BGB, je Forderung einmal)"
    print(json.dumps(r, ensure_ascii=False, indent=2))


def cmd_gesendet(args):
    if len(args) not in (2, 3) or args[1] not in ("1", "2", "3"):
        g.ende("Aufruf: gesendet BELEG-ID 1|2|3 [DATUM]")
    w, d = g.ordner(), g.datum(args[2]) if len(args) == 3 else date.today()
    if not d:
        g.ende("DATUM ist unlesbar.")
    rechnung(w, args[0])
    m = g.laden(w / "mahnungen.json", {})
    m.setdefault(args[0], {}).setdefault("stufen", {})[args[1]] = d.isoformat()
    g.speichern(w / "mahnungen.json", m)
    print("Gemerkt.")


def cmd_ruhen(args):
    if len(args) < 2:
        g.ende("Aufruf: ruhen BELEG-ID GRUND")
    w = g.ordner()
    rechnung(w, args[0])
    m, grund = g.laden(w / "mahnungen.json", {}), " ".join(args[1:])
    m.setdefault(args[0], {})["ruht"] = "" if grund.lower() == "aufheben" else grund
    g.speichern(w / "mahnungen.json", m)
    print("Gespeichert.")


if __name__ == "__main__":
    f = globals().get("cmd_" + sys.argv[1]) if len(sys.argv) > 1 else None
    if not f:
        print(__doc__)
        sys.exit(1)
    f(sys.argv[2:])

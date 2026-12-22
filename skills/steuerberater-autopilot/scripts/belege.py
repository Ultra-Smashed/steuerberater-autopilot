#!/usr/bin/env python3
"""Steuerberater-Autopilot: Belege ablegen, benennen, Doppelte erkennen.

Alles liegt im Buchhaltungsordner (BUCHHALTUNG=PFAD oder aktueller Ordner). Originale werden
kopiert, nie verändert und nie gelöscht.

  einrichten PFAD [KEY=WERT ...]     Ordner anlegen bzw. Einstellungen ändern (Listen mit Komma)
  einstellungen                      Einstellungen anzeigen
  eingang                            Dateien in eingang/ zeigen, die noch nicht abgelegt sind
  lesen DATEI.xml                    E-Rechnung (XRechnung, ZUGFeRD-XML) auslesen
  ablegen DATEI --datum T --lieferant NAME --brutto X [--nummer NR] [--waehrung EUR]
          [--art eingang|ausgang] [--quelle mail:ID] [--notiz TEXT] [--trotzdem]
          [--steuer S] [--kategorie K] [--ustid X] [--faellig T]   siehe angaben
                                     brutto negativ = Gutschrift. Bei ausgang ist NAME der Kunde.
  angaben BELEG-ID [--steuer S] [--kategorie K] [--ustid X] [--faellig T]
                                     S: 19 | 7 | 0 | rc-eu | rc-drittland | ig-lieferung | ausfuhr (eigene Warenrechnungen) | 19:36,40+7:50,00 (Brutto je Satz)
                                     K: siehe kontierung.py kategorien. ustid: USt-ID des Kunden bei rc-eu
                                     faellig: Zahlungsziel eigener Rechnungen
  notiz BELEG-ID TEXT                z. B. Anlass und Teilnehmer einer Bewirtung ergänzen
  liste [JJJJ-MM]                    abgelegte Belege als JSON
  pruefen                            sind alle Dateien noch da und unverändert?
  neu ID [ID ...]                    gibt nur die Quellen aus (z. B. mail:123), die noch nicht erledigt sind
  merken ID [ID ...]                 Quellen als erledigt merken
"""
import hashlib
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import gemeinsam as g


def index(w):
    return g.laden(w / "belege.json", [])


def cmd_einrichten(args):
    if not args:
        g.ende("PFAD fehlt.")
    w = Path(args[0]).expanduser()
    e = g.laden(w / g.MARKE, {})
    for paar in args[1:]:
        k, sep, v = paar.partition("=")
        if not sep or k not in g.STANDARD:
            g.ende(f"Unbekannte Einstellung: {k}. Erlaubt: {', '.join(g.STANDARD)}")
        s = g.STANDARD[k]
        if isinstance(s, bool):
            if v.lower() not in ("ja", "nein"):
                g.ende(f"{k} braucht ja oder nein.")
            e[k] = v.lower() == "ja"
        elif isinstance(s, int):
            e[k] = int(v)
        else:
            e[k] = [t.strip() for t in v.split(",") if t.strip()] if isinstance(s, list) else v.strip()
    for u in ("eingang", "bank", "verkaeufe", "protokoll"):
        (w / u).mkdir(parents=True, exist_ok=True)
    g.speichern(w / g.MARKE, {**g.STANDARD, **e})
    print(json.dumps({"ordner": str(w), **g.einstellungen(w)}, ensure_ascii=False, indent=2))


def cmd_einstellungen(_):
    w = g.ordner()
    print(json.dumps({"ordner": str(w), **g.einstellungen(w)}, ensure_ascii=False, indent=2))


def pruefsumme(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def cmd_eingang(_):
    w = g.ordner()
    da = {b["sha256"] for b in index(w)}
    weg = set(g.laden(w / "erledigt.json", []))
    for p in sorted((w / "eingang").rglob("*")):
        if p.is_file() and not p.name.startswith(".") and pruefsumme(p) not in da \
                and f"datei:{p.name}" not in weg:
            print(p)


# ------------------------------------------------------------- E-Rechnung

def e_rechnung(pfad):
    roh = Path(pfad).read_bytes()
    if b"<!DOCTYPE" in roh or b"<!ENTITY" in roh:
        g.ende("XML mit DOCTYPE wird aus Sicherheitsgründen nicht gelesen.")
    r = ET.fromstring(roh)

    def text(*pfade):
        for p in pfade:
            x = r.find("/".join("{*}" + t for t in p.split("/")))
            if x is not None and (x.text or "").strip():
                return x.text.strip()
        return ""
    art = r.tag.split("}")[-1]
    if art == "CrossIndustryInvoice":
        t = "SupplyChainTradeTransaction/ApplicableHeader"
        d = {"nummer": text("ExchangedDocument/ID"),
             "datum": text("ExchangedDocument/IssueDateTime/DateTimeString"),
             "lieferant": text(f"{t}TradeAgreement/SellerTradeParty/Name"),
             "kunde": text(f"{t}TradeAgreement/BuyerTradeParty/Name"),
             "waehrung": text(f"{t}TradeSettlement/InvoiceCurrencyCode") or "EUR",
             "brutto": text(f"{t}TradeSettlement/SpecifiedTradeSettlementHeaderMonetarySummation/GrandTotalAmount")}
        gut = text("ExchangedDocument/TypeCode") == "381"
    elif art in ("Invoice", "CreditNote"):
        s, k = "AccountingSupplierParty/Party", "AccountingCustomerParty/Party"
        d = {"nummer": text("ID"), "datum": text("IssueDate"),
             "lieferant": text(f"{s}/PartyLegalEntity/RegistrationName", f"{s}/PartyName/Name"),
             "kunde": text(f"{k}/PartyLegalEntity/RegistrationName", f"{k}/PartyName/Name"),
             "waehrung": text("DocumentCurrencyCode") or "EUR",
             "brutto": text("LegalMonetaryTotal/TaxInclusiveAmount")}
        gut = art == "CreditNote" or text("InvoiceTypeCode") == "381"
    else:
        g.ende(f"Keine E-Rechnung (Wurzel {art}).")
    dt = g.datum(d["datum"])
    d["datum"] = dt.isoformat() if dt else ""
    if gut and d["brutto"] and not d["brutto"].startswith("-"):
        d["brutto"] = "-" + d["brutto"]
    d["fehlt"] = [x for x in ("datum", "lieferant", "brutto") if not d[x]]
    return d


def cmd_lesen(args):
    if len(args) != 1:
        g.ende("Aufruf: lesen DATEI.xml")
    try:
        print(json.dumps(e_rechnung(args[0]), ensure_ascii=False, indent=2))
    except ET.ParseError as f:
        g.ende(f"XML nicht lesbar ({f}).")


# ------------------------------------------------------------- Ablage

def sauber(t):
    t = re.sub(r"[^\w äöüÄÖÜß.-]+", " ", t)
    return re.sub(r"[\s_]+", "-", t).strip("-.")[:50] or "Unbekannt"


def doppelt(idx, neu):
    for b in idx:
        if b["art"] != neu["art"] or b["waehrung"] != neu["waehrung"]:
            continue
        gleich = g.woerter(b["lieferant"]) & g.woerter(neu["lieferant"]) or \
            b["lieferant"].lower() == neu["lieferant"].lower()
        if not gleich:
            continue
        nr = lambda x: re.sub(r"\W", "", x["nummer"]).lower()
        if nr(b) and nr(neu):
            if nr(b) == nr(neu):
                return b, "gleiche Rechnungsnummer"
        elif b["brutto_cent"] == neu["brutto_cent"] and b["datum"] == neu["datum"]:
            return b, "gleicher Anbieter, Betrag und Tag"
    return None, None


def steuer_pruefen(text, brutto_cent):
    """'19' -> [['19', brutto]], '19:36,40+7:50,00' -> [['19', 3640], ['7', 5000]]"""
    if text in ("19", "7", "0", "rc-eu", "rc-drittland", "ig-lieferung", "ausfuhr"):
        return [[text, brutto_cent]]
    teile = []
    for t in text.split("+"):
        satz, _, betrag = t.partition(":")
        c = g.cent(betrag) if betrag else None
        if satz.strip() not in ("19", "7", "0") or c is None:
            g.ende("--steuer: 19, 7, 0, rc-eu, rc-drittland, ig-lieferung, ausfuhr oder z. B. 19:36,40+7:50,00")
        teile.append([satz.strip(), c])
    if sum(c for _, c in teile) != brutto_cent:
        g.ende(f"Die Teilbeträge ergeben {g.eur(sum(c for _, c in teile))}, der Beleg hat {g.eur(brutto_cent)}.")
    return teile


def angaben(b, o):
    if o.get("steuer"):
        b["steuer"] = steuer_pruefen(o["steuer"].strip(), b["brutto_cent"])
    if o.get("kategorie"):
        kat = json.loads((g.HIER.parent / "daten" / "kategorien.json").read_text(encoding="utf-8"))["kategorien"]
        if o["kategorie"] not in kat:
            g.ende(f"Kategorie {o['kategorie']} gibt es nicht. Erlaubt: {', '.join(kat)}")
        b["kategorie"] = o["kategorie"]
    if o.get("ustid"):
        u = re.sub(r"\s", "", o["ustid"]).upper()
        if not re.fullmatch(r"[A-Z]{2}[A-Z0-9+*]{2,13}", u):
            g.ende("--ustid sieht nicht wie eine USt-ID aus (z. B. ATU12345678).")
        b["ustid"] = u
    if o.get("faellig"):
        f = g.datum(o["faellig"])
        if not f or f.isoformat() < b["datum"]:
            g.ende("--faellig ist unlesbar oder liegt vor dem Rechnungsdatum.")
        b["faellig"] = f.isoformat()


def ablegen(w, datei, o):
    p = Path(datei)
    if not p.is_file():
        g.ende(f"Datei fehlt: {p}")
    if not p.stat().st_size:
        g.ende(f"Datei ist leer: {p}")
    d, c = g.datum(o.get("datum")), g.cent(o.get("brutto"))
    if not d:
        g.ende("--datum fehlt oder ist unlesbar (z. B. 2027-01-31).")
    if c is None:
        g.ende("--brutto fehlt oder ist unlesbar.")
    if not o.get("lieferant", "").strip():
        g.ende("--lieferant fehlt.")
    art = o.get("art", "eingang")
    if art not in ("eingang", "ausgang"):
        g.ende("--art ist eingang oder ausgang.")
    idx, sha = index(w), pruefsumme(p)
    for b in idx:
        if b["sha256"] == sha:
            return {"ergebnis": "schon_da", "id": b["id"], "datei": b["datei"]}
    neu = {"id": "B-" + sha[:10], "art": art, "datum": d.isoformat(), "lieferant": o["lieferant"].strip(),
           "nummer": o.get("nummer", "").strip(), "brutto_cent": c, "waehrung": o.get("waehrung", "EUR").upper(),
           "quelle": o.get("quelle", ""), "notiz": o.get("notiz", ""), "sha256": sha,
           "abgelegt": date.today().isoformat()}
    angaben(neu, o)
    alt, grund = doppelt(idx, neu)
    if alt and not o.get("trotzdem"):
        return {"ergebnis": "vielleicht_doppelt", "grund": grund, "id": alt["id"], "datei": alt["datei"],
                "hinweis": "Nicht abgelegt. Beide ansehen, dann ggf. mit --trotzdem."}
    ziel = w / neu["datum"][:7] / "belege"
    ziel.mkdir(parents=True, exist_ok=True)
    betrag = f"{abs(c) // 100},{abs(c) % 100:02d}"
    name = f"{neu['datum']}_{sauber(neu['lieferant'])}_{'Gutschrift-' if c < 0 else ''}{betrag}"
    name += ("" if neu["waehrung"] == "EUR" else "-" + sauber(neu["waehrung"])) + ("_Ausgang" if art == "ausgang" else "")
    f, n = ziel / (name + p.suffix.lower()), 2
    while f.exists():
        f, n = ziel / f"{name}_{n}{p.suffix.lower()}", n + 1
    shutil.copy2(p, f)
    if pruefsumme(f) != sha:
        g.ende(f"Kopie stimmt nicht mit dem Original überein: {f}")
    neu["datei"] = f.relative_to(w).as_posix()
    g.speichern(w / "belege.json", idx + [neu])
    return {"ergebnis": "abgelegt", "id": neu["id"], "datei": neu["datei"]}


def cmd_ablegen(args):
    frei, o = g.optionen(args, ("datum", "lieferant", "brutto", "nummer", "waehrung", "art", "quelle", "notiz",
                                "steuer", "kategorie", "ustid", "faellig"), ("trotzdem",))
    if len(frei) != 1:
        g.ende("Genau eine DATEI angeben.")
    print(json.dumps(ablegen(g.ordner(), frei[0], o), ensure_ascii=False))


def cmd_angaben(args):
    frei, o = g.optionen(args, ("steuer", "kategorie", "ustid", "faellig"))
    if len(frei) != 1 or not o:
        g.ende("Aufruf: angaben BELEG-ID [--steuer S] [--kategorie K] [--ustid X] [--faellig T]")
    w = g.ordner()
    idx = index(w)
    b = next((b for b in idx if b["id"] == frei[0]), None)
    if not b:
        g.ende(f"Beleg {frei[0]} gibt es nicht.")
    angaben(b, o)
    g.speichern(w / "belege.json", idx)
    print("Gespeichert.")


def cmd_notiz(args):
    if len(args) != 2:
        g.ende("Aufruf: notiz BELEG-ID TEXT")
    w = g.ordner()
    idx = index(w)
    b = next((b for b in idx if b["id"] == args[0]), None)
    if not b:
        g.ende(f"Beleg {args[0]} gibt es nicht.")
    b["notiz"] = args[1]
    g.speichern(w / "belege.json", idx)
    print("Notiz gespeichert.")


def cmd_liste(args):
    print(json.dumps([b for b in index(g.ordner()) if not args or b["datum"].startswith(args[0])],
                     ensure_ascii=False, indent=2))


def cmd_pruefen(_):
    w = g.ordner()
    fehler = []
    for b in index(w):
        p = w / b["datei"]
        if not p.exists():
            fehler.append(f"fehlt: {b['datei']}")
        elif pruefsumme(p) != b["sha256"]:
            fehler.append(f"verändert: {b['datei']}")
    print("\n".join(fehler) or f"Alle {len(index(w))} Belege da und unverändert.")
    sys.exit(1 if fehler else 0)


def cmd_neu(args):
    da = set(g.laden(g.ordner() / "erledigt.json", []))
    print("\n".join(i for i in args if i not in da))


def cmd_merken(args):
    w = g.ordner()
    da = g.laden(w / "erledigt.json", [])
    neu = [i for i in dict.fromkeys(args) if i not in set(da)]
    g.speichern(w / "erledigt.json", da + neu)
    print(f"{len(neu)} neu gemerkt.")


if __name__ == "__main__":
    f = globals().get("cmd_" + sys.argv[1]) if len(sys.argv) > 1 else None
    if not f:
        print(__doc__)
        sys.exit(1)
    f(sys.argv[2:])

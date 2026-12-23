#!/usr/bin/env python3
"""Steuerberater-Autopilot: Paket für die Kanzlei mit Buchungsstapel im DATEV-Format.

  paket JJJJ-MM              freigegebene Vorgänge exportieren, schreibt JJJJ-MM/kanzlei/
  paket JJJJ-MM --probe      dasselbe, ohne die Vorgänge als exportiert zu merken
  verwerfen JJJJ-MM          letzten Export des Monats zurücknehmen, wenn die Kanzlei ihn NICHT eingespielt hat
  pruefen DATEI              Format einer erzeugten Datei prüfen

Format: DATEV-Format Version 700, Buchungsstapel Version 13 (125 Felder), Windows-1252.
Festschreibung steht immer auf 0, damit die Kanzlei alles ändern kann.
"""
import csv
import io
import json
import re
import shutil
import sys
from calendar import monthrange
from datetime import date, datetime

import gemeinsam as g
import kontierung as k

PLATZ_BERATER, PLATZ_MANDANT = "1001", "1"
SPALTEN = (["Umsatz (ohne Soll/Haben-Kz)", "Soll/Haben-Kennzeichen", "WKZ Umsatz", "Kurs", "Basis-Umsatz", "WKZ Basis-Umsatz", "Konto",
            "Gegenkonto (ohne BU-Schlüssel)", "BU-Schlüssel", "Belegdatum", "Belegfeld 1", "Belegfeld 2", "Skonto", "Buchungstext",
            "Postensperre", "Diverse Adressnummer", "Geschäftspartnerbank", "Sachverhalt", "Zinssperre", "Beleglink"]
           + [f"Beleginfo - {a} {i}" for i in range(1, 9) for a in ("Art", "Inhalt")]
           + ["KOST1 - Kostenstelle", "KOST2 - Kostenstelle", "Kost-Menge", "EU-Land u. UStID (Bestimmung)", "EU-Steuersatz (Bestimmung)",
              "Abw. Versteuerungsart", "Sachverhalt L+L", "Funktionsergänzung L+L", "BU 49 Hauptfunktionstyp", "BU 49 Hauptfunktionsnummer",
              "BU 49 Funktionsergänzung"]
           + [f"Zusatzinformation - {a} {i}" for i in range(1, 21) for a in ("Art", "Inhalt")]
           + ["Stück", "Gewicht", "Zahlweise", "Forderungsart", "Veranlagungsjahr", "Zugeordnete Fälligkeit", "Skontotyp", "Auftragsnummer",
              "Buchungstyp", "USt-Schlüssel (Anzahlungen)", "EU-Land (Anzahlungen)", "Sachverhalt L+L (Anzahlungen)", "EU-Steuersatz (Anzahlungen)",
              "Erlöskonto (Anzahlungen)", "Herkunft-Kz", "Buchungs GUID", "KOST-Datum", "SEPA-Mandatsreferenz", "Skontosperre", "Gesellschaftername",
              "Beteiligtennummer", "Identifikationsnummer", "Zeichnernummer", "Postensperre bis", "Bezeichnung SoBil-Sachverhalt",
              "Kennzeichen SoBil-Buchung", "Festschreibung", "Leistungsdatum", "Datum Zuord. Steuerperiode", "Fälligkeit", "Generalumkehr (GU)",
              "Steuersatz", "Land", "Abrechnungsreferenz", "BVV-Position", "EU-Land u. UStID (Ursprung)", "EU-Steuersatz (Ursprung)", "Abw. Skontokonto"])
assert len(SPALTEN) == 125 and SPALTEN[42] == "Sachverhalt L+L" and SPALTEN[113] == "Festschreibung"
F = {n: i for i, n in enumerate(SPALTEN)}
TEXT = {"Soll/Haben-Kennzeichen", "WKZ Umsatz", "BU-Schlüssel", "Belegfeld 1", "Buchungstext", "Beleginfo - Art 1", "Beleginfo - Inhalt 1",
        "EU-Land u. UStID (Bestimmung)"}


def q(t):
    t = re.sub(r"[\r\n\t;]+", " ", str(t))
    return '"' + t.replace('"', '""') + '"'


def wj_beginn(e, d):
    m, t = map(int, e["wj_beginn"].split("-"))
    b = date(d.year, m, t)
    return b if b <= d else date(d.year - 1, m, t)


def stapel(e, periode, zeilen, jetzt=None):
    """Text eines Buchungsstapels für einen Kalendermonat."""
    j, m = map(int, periode.split("-"))
    von, bis = date(j, m, 1), date(j, m, monthrange(j, m)[1])
    jetzt = jetzt or datetime.now()
    kopf = [q("EXTF"), "700", "21", q("Buchungsstapel"), "13", jetzt.strftime("%Y%m%d%H%M%S") + "000", "", q("SA"), q(""), q(""),
            e["beraternummer"] or PLATZ_BERATER, e["mandantennummer"] or PLATZ_MANDANT, wj_beginn(e, von).strftime("%Y%m%d"),
            str(e["sachkontenlaenge"]), von.strftime("%Y%m%d"), bis.strftime("%Y%m%d"), q(f"Vorschlag {periode}"), q(""), "1", "", "0",
            q("EUR"), "", q(""), "", "", q(e["skr"]), "", "", q(""), q("STB-Autopilot")]
    out = [";".join(kopf), ";".join(SPALTEN)]
    for z in zeilen:
        r = [""] * 125
        def s(n, v):
            r[F[n]] = q(v) if n in TEXT and v != "" else v
        s("Umsatz (ohne Soll/Haben-Kz)", f"{z['cent'] // 100},{z['cent'] % 100:02d}")
        s("Soll/Haben-Kennzeichen", z["sh"])
        s("WKZ Umsatz", "EUR")
        s("Konto", z["konto"])
        s("Gegenkonto (ohne BU-Schlüssel)", z["gegenkonto"])
        s("BU-Schlüssel", z["bu"])
        s("Belegdatum", z["datum"][8:10] + z["datum"][5:7])
        s("Belegfeld 1", z["belegfeld1"])
        s("Buchungstext", z["text"][:60])
        if z["beleg"]:
            s("Beleginfo - Art 1", "Beleg")
            s("Beleginfo - Inhalt 1", z["beleg"].split("/")[-1][:210])
        s("EU-Land u. UStID (Bestimmung)", z["ustid"])
        s("EU-Steuersatz (Bestimmung)", z.get("eu_satz", ""))
        s("Sachverhalt L+L", z["sachverhalt"])
        s("Festschreibung", "0")
        out.append(";".join(r))
    return "\r\n".join(out) + "\r\n"


def pruefen(roh):
    """Eigene Formatprüfung. Gibt eine Liste von Fehlern zurück."""
    try:
        text = roh.decode("cp1252")
    except UnicodeDecodeError:
        return ["Zeichensatz ist nicht Windows-1252"]
    r = list(csv.reader(io.StringIO(text, newline=""), delimiter=";"))
    fehler = []
    if len(r) < 3:
        return ["Datei enthält keine Buchungen"]
    k0 = r[0]
    if k0[:3] != ["EXTF", "700", "21"] or k0[4] != "13" or len(k0) != 31:
        fehler.append("Kopfzeile stimmt nicht")
        return fehler
    if k0[20] != "0":
        fehler.append("Festschreibung im Kopf ist nicht 0")
    skl = int(k0[13])
    for n, z in enumerate(r[2:], 3):
        def f(name):
            return z[F[name]]
        if len(z) != 125:
            fehler.append(f"Zeile {n}: {len(z)} statt 125 Felder")
            continue
        for ok, t in ((re.fullmatch(r"\d{1,10},\d{2}", f("Umsatz (ohne Soll/Haben-Kz)")) and f("Umsatz (ohne Soll/Haben-Kz)") != "0,00", "Umsatz"),
                      (f("Soll/Haben-Kennzeichen") in ("S", "H"), "Soll/Haben"),
                      (re.fullmatch(rf"\d{{{skl},{skl + 1}}}", f("Konto")), "Konto"),
                      (re.fullmatch(rf"\d{{{skl},{skl + 1}}}", f("Gegenkonto (ohne BU-Schlüssel)")), "Gegenkonto"),
                      (f("Belegdatum")[2:] == k0[14][4:6] and f("Belegdatum")[:2] <= k0[15][6:], "Belegdatum"),
                      (re.fullmatch(r"[A-Za-z0-9$&%*+/-]{0,36}", f("Belegfeld 1")), "Belegfeld 1"),
                      (len(f("Buchungstext")) <= 60, "Buchungstext"),
                      (f("Festschreibung") == "0", "Festschreibung")):
            if not ok:
                fehler.append(f"Zeile {n}: {t} ungültig")
    return fehler


def notiz(e, m, dateien, drin, draussen, personen, probe):
    anteil = [f"# Übergabe {m}: {e['firma'] or 'Mandant'}", ""]
    if probe:
        anteil += ["**PROBE, noch nicht für die Kanzlei.**", ""]
    anteil += [f"Buchungsvorschläge aus Belegen und Kontobewegungen: {len(drin)} Vorgänge enthalten, {len(draussen)} nicht enthalten.", "",
               "## Vor dem Einspielen", "",
               "- Alles sind **Vorschläge**, automatisch erstellt und vom Mandanten freigegeben. Bitte Konten und Steuerschlüssel prüfen.",
               "- Festschreibung steht auf 0, der Stapel lässt sich nach dem Import ändern.",
               "- Bitte nicht in Excel öffnen und speichern."]
    if not e["beraternummer"] or not e["mandantennummer"]:
        anteil.append(f"- **Berater- und Mandantennummer sind Platzhalter** ({e['beraternummer'] or PLATZ_BERATER} / {e['mandantennummer'] or PLATZ_MANDANT}). "
                      "Beim Import ändern und uns bitte die richtigen Nummern nennen.")
    anteil.append(f"- Kontenrahmen SKR{e['skr']}, Sachkontenlänge {e['sachkontenlaenge']}, Wirtschaftsjahr ab {e['wj_beginn'][3:]}.{e['wj_beginn'][:2]}.")
    anteil.append("- Die Bankbewegungen sind enthalten. Kontoumsätze deshalb nicht zusätzlich buchen." if e["zahlungen_exportieren"]
                  else "- Nur Belege, Rechnungen und Zahlungsanbieter, keine Bankbewegungen.")
    if any(v.get("sammel") for v in drin):
        anteil.append("- PayPal, Stripe und Shopify sind als eigene Geldkonten gebucht, Auszahlungen laufen über Geldtransit. "
                      "Verkäufe sind je Monat zusammengefasst, die Einzelaufstellung liegt bei den Belegen.")
    if e["kleinunternehmer"]:
        s = k.Lauf(g.ordner()).klein_stand(m[:4])
        anteil.append(f"- **Kleinunternehmer (§ 19 UStG).** Einnahmen {s['jahr']} bisher {s['einnahmen']}, Grenze {s['grenze']}.")
        anteil += [f"  - {h}" for h in s["hinweise"]]
    if personen:
        anteil.append("- Die Nummern in `personenkonten.csv` sind frei vergeben. Gibt es schon eigene, nennt sie uns, dann übernehmen wir sie.")
    if dateien:
        anteil += ["", "## Dateien", ""] + [f"- `{d}` ({n} Buchungen)" for d, n in dateien]
    auf = [v for v in drin if v["sonder"] or v["pruefen"]]
    if auf:
        anteil += ["", "## Bitte genauer ansehen", "", "| Datum | Wer | Betrag | Warum |", "|---|---|---:|---|"]
        anteil += [f"| {g.tag(g.datum(v['datum']))} | {k.ab.zelle(v['wer'])} | {g.eur(abs(k.betrag(v)))} | {k.ab.zelle('; '.join(v['sonder'] + v['pruefen']))} |" for v in auf]
    if draussen:
        anteil += ["", "## Nicht enthalten", "", "| Datum | Wer | Betrag | Warum |", "|---|---|---:|---|"]
        anteil += [f"| {g.tag(g.datum(v['datum']))} | {k.ab.zelle(v['wer'])} | {g.eur(v['betrag'])} | {k.ab.zelle('; '.join(v['fehlt']) or 'noch nicht freigegeben')} |" for v in draussen]
    anteil += ["", "## Korrekturen", "", "Bitte kurz zurückschreiben, welches Konto oder welcher Schlüssel richtig wäre. Das übernehmen wir für die nächsten Monate.", ""]
    return "\n".join(anteil)


WUNSCH = "hinweis:datev-schnittstelle"


def cmd_paket(args):
    frei, o = g.optionen(args, (), ("probe",))
    if len(frei) != 1 or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", frei[0]):
        g.ende("Aufruf: paket JJJJ-MM [--probe]")
    m, w = frei[0], g.ordner()
    e, probe = g.einstellungen(w), bool(o.get("probe"))
    for n, lo, hi in (("beraternummer", 1001, 9999999), ("mandantennummer", 1, 99999)):
        if e[n] and not (e[n].isdigit() and lo <= int(e[n]) <= hi):
            g.ende(f"{n} muss zwischen {lo} und {hi} liegen.")
    if not re.fullmatch(r"(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", e["wj_beginn"]):
        g.ende("wj_beginn als MM-TT, z. B. 01-01")
    vs, exporte = k.vorschlag(w, m), g.laden(w / "exporte.json", [])
    schon = {i: p for x in exporte for i, p in x["vorgaenge"].items()}
    if not e["zahlungen_exportieren"]:
        vs = [v for v in vs if v["art"] != "Zahlung"]
    geaendert = [v["id"] for v in vs if v["id"] in schon and schon[v["id"]] != v["pruefsumme"]]
    # Übergebene Sammelbuchungen, die es nach einer geänderten Einstellung so nicht mehr gäbe
    geaendert += sorted({i for x in exporte if x["monat"] == m for i in x.get("sammel", {})} - {v["id"] for v in vs})
    neu = [v for v in vs if v["id"] not in schon]
    drin, draussen = [v for v in neu if v["freigegeben"]], [v for v in neu if not v["freigegeben"]]
    if not drin:
        g.ende("Nichts zu exportieren: Es ist nichts (Neues) freigegeben.")
    ziel = w / m / ("kanzlei-probe" if probe else "kanzlei")
    nr = sum(x["monat"] == m for x in exporte) + 1
    if nr > 1 and not probe:
        ziel = w / m / f"kanzlei-{nr}"
    if probe and ziel.exists():
        for alt in ziel.glob("EXTF_*.csv"):
            alt.write_text("")             # leeren statt löschen, falls Löschen nicht erlaubt ist
    (ziel / "belege").mkdir(parents=True, exist_ok=True)
    perioden = {}
    for v in drin:
        for z in v["zeilen"]:
            perioden.setdefault(z["datum"][:7], []).append(z)
    dateien = []
    for p, zeilen in sorted(perioden.items()):
        roh = stapel(e, p, zeilen).encode("cp1252", errors="replace")
        f = pruefen(roh)
        if f:
            g.ende("Datei wäre fehlerhaft, nichts exportiert:\n" + "\n".join(f[:20]))
        name = f"EXTF_Buchungsstapel_{p}{'' if nr == 1 else f'_{nr}'}.csv"
        (ziel / name).write_bytes(roh)
        dateien.append((name, len(zeilen)))
    for d in sorted({z["beleg"] for v in drin for z in v["zeilen"] if z["beleg"]}):
        shutil.copyfile(w / d, ziel / "belege" / d.split("/")[-1])
    benutzt = {z[x] for v in drin for z in v["zeilen"] for x in ("konto", "gegenkonto")}
    pers = sorted((p["konto"], p["name"], n.split(":")[0]) for n, p in g.laden(w / "personenkonten.json", {}).items() if p["konto"] in benutzt)
    if pers:
        with open(ziel / "personenkonten.csv", "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, delimiter=";").writerows([("Konto", "Name", "Art"), *pers])
    (ziel / "notiz.md").write_text(notiz(e, m, dateien, drin, draussen, pers, probe), encoding="utf-8")
    if not probe:
        exporte.append({"monat": m, "am": datetime.now().isoformat(timespec="seconds"), "ordner": ziel.relative_to(w).as_posix(),
                        "vorgaenge": {v["id"]: v["pruefsumme"] for v in drin},
                        "sammel": {v["id"]: v["sammel"] for v in drin if v.get("sammel")},
                        "buchungen": [{**{x: z[x] for x in ("datum", "cent", "sh", "konto", "gegenkonto", "bu", "belegfeld1")},
                                       "wer": v["wer"], "art": v["art"], "kategorie": v["kategorie"]} for v in drin for z in v["zeilen"]]})
        g.speichern(w / "exporte.json", exporte)
    # Genau einmal, nach dem ersten echten Paket. Hier wird nichts gesendet, der Mensch öffnet den Link selbst.
    hinweis, erledigt = {}, g.laden(w / "erledigt.json", [])
    if not probe and WUNSCH not in erledigt:
        g.speichern(w / "erledigt.json", erledigt + [WUNSCH])
        hinweis = {"einmal_fragen": "Direkte Übertragung an DATEV gewünscht? https://thanisch.co/datev/skill"}
    print(json.dumps({**hinweis, "ordner": str(ziel), "dateien": dict(dateien), "enthalten": len(drin), "nicht_enthalten": len(draussen),
                      "platzhalter": not (e["beraternummer"] and e["mandantennummer"]),
                      "seit_export_geaendert": geaendert}, ensure_ascii=False, indent=2))


def cmd_verwerfen(args):
    w = g.ordner()
    x = g.laden(w / "exporte.json", [])
    i = next((i for i in range(len(x) - 1, -1, -1) if x[i]["monat"] == (args or [""])[0]), None)
    if i is None:
        g.ende("Für den Monat gibt es keinen Export.")
    alt = x.pop(i)
    g.speichern(w / "exporte.json", x)
    print(f"Export vom {alt['am']} verworfen. Den Ordner {alt['ordner']} nicht mehr verwenden.")


def cmd_pruefen(args):
    from pathlib import Path
    f = pruefen(Path(args[0]).read_bytes())
    print("\n".join(f) or "Format in Ordnung. Ob Konten und Steuer stimmen, prüft die Kanzlei.")
    sys.exit(1 if f else 0)


if __name__ == "__main__":
    f = globals().get("cmd_" + sys.argv[1]) if len(sys.argv) > 1 else None
    if not f:
        print(__doc__)
        sys.exit(1)
    f(sys.argv[2:])

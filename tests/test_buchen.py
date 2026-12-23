"""Buchungsvorschläge und DATEV-Datei. Erwartete Buchungen sind von Hand festgelegt, nicht aus dem Script übernommen."""
import csv
import io
import json
import shutil
import unittest

import test_sammeln as ts
import datev
import kontierung as k
import gemeinsam as g

# Datei: (Steuer, Kategorie). Ausgangsrechnungen ohne Kategorie.
ANGABEN = {"scan_001": ("19", "miete"), "invoice-88121": ("rc-eu", "software"), "receipt_usd": ("rc-drittland", "software"),
           "trattoria": ("19:36,40+7:50,00", "bewirtung"), "kamera": ("19", "anschaffung"), "druck_a": ("19", "werbung"),
           "druck_b": ("19", "werbung"), "texterin": ("0", "fremdleistung"), "hotel": ("7:193,00+19:21,00", "reise-hotel"),
           "bahn": ("7", "reise-fahrt"), "gutschrift_druck": ("19", "werbung"), "versicherung": ("0", "versicherung"),
           "offen_design": ("19", "werbung"), "tanken": ("19", "reise-fahrt"), "RE-2027-001": ("19", ""), "RE-2027-002": ("19", "")}

# EÜR, SKR04: (Datum, Betrag, S/H des Bankkontos 1800, Gegenkonto, BU, Sachverhalt)
ZAHLUNG = """
2027-01-04 297,50 H 6310 9 -
2027-01-04 312,00 H 6400 - -
2027-01-11 1842,00 H 3820 - -
2027-01-12 970,00 H 5900 - -
2027-01-15 2380,00 S 4400 - -
2027-01-18 119,00 H 6600 9 -
2027-01-18 59,50 H 6600 9 -
2027-01-25 23,80 S 6600 9 -
2027-01-29 1350,00 H 1460 - -
2027-01-29 12,90 H 6855 - -
2027-01-06 49,00 H 6837 94 7
2027-01-08 111,32 H 6837 94 1
2027-01-12 25,48 H 6640 9 -
2027-01-12 10,92 H 6644 9 -
2027-01-12 35,00 H 6640 8 -
2027-01-12 15,00 H 6644 8 -
2027-01-12 6,02 H 6640 - -
2027-01-12 2,58 H 6644 - -
2027-01-14 2499,00 H 0690 9 -
2027-01-19 89,90 H 6673 8 -
2027-01-21 64,02 H 6673 9 -
2027-01-21 193,00 H 6680 8 -
2027-01-21 21,00 H 6680 9 -
2027-01-20 500,00 H 2100 - -
"""


class Buchen(ts.Basis):
    def monat(self, *einst):
        self.cli("belege.py", "einrichten", str(self.w), "skr=04", "startmonat=2027-01", "eigene_konten=Kreditkartenabrechnung",
                 "bankkonten=giro=1800,karte=1800", *einst)
        shutil.copytree(ts.T / "bank", self.w / "bank", dirs_exist_ok=True)
        self.ids = {}
        for x in json.loads((ts.T / "soll.json").read_text(encoding="utf-8"))["belege"]:
            n = x["datei"][:-4]
            s, kat = ANGABEN[n]
            o = {**x, "steuer": s, "kategorie": kat}
            if n == "trattoria":
                o["notiz"] = "Anlass: Projektstart · Teilnehmer: A. Beispiel, B. Muster"
            self.ids[n] = ts.b.ablegen(self.w, ts.T / "eingang" / x["datei"], o)["id"]
        for u in ts.a.umsaetze(self.w)[0]:
            if "Privatentnahme" in u["zweck"]:
                self.cli("abgleich.py", "entscheiden", u["id"], "privat")
            if "Kreditkarten" in u["name"]:
                self.cli("abgleich.py", "entscheiden", u["id"], "umbuchung")

    def vorgaenge(self, m="2027-01"):
        return k.vorschlag(self.w, m)

    def zeilen(self, datei):
        r = list(csv.reader(io.StringIO(datei.read_bytes().decode("cp1252"), newline=""), delimiter=";"))
        return [dict(zip(r[1], z)) for z in r[2:]]

    def paket(self, *a, ok=True):
        return self.cli("datev.py", "paket", "2027-01", *a, ok=ok)

    def test_euer_ganzer_monat(self):
        self.monat()
        self.cli("kontierung.py", "freigeben", "2027-01", "--alle")
        r = json.loads(self.paket().stdout)
        self.assertEqual(list(r["dateien"]), ["EXTF_Buchungsstapel_2027-01.csv"])
        d = self.w / "2027-01" / "kanzlei" / "EXTF_Buchungsstapel_2027-01.csv"
        ist = sorted((f"2027-{z['Belegdatum'][2:]}-{z['Belegdatum'][:2]}", z["Umsatz (ohne Soll/Haben-Kz)"], z["Soll/Haben-Kennzeichen"],
                      z["Gegenkonto (ohne BU-Schlüssel)"], z["BU-Schlüssel"] or "-", z["Sachverhalt L+L"] or "-") for z in self.zeilen(d))
        self.assertEqual(ist, sorted(tuple(z.split()) for z in ZAHLUNG.strip().splitlines()))
        self.assertEqual({z["Konto"] for z in self.zeilen(d)}, {"1800"})
        # jede Zahlung geht auf den Cent auf
        ums = {u["id"]: u for u in ts.a.umsaetze(self.w)[0]}
        for v in self.vorgaenge():
            if v["zeilen"]:
                self.assertEqual(k.betrag(v), -ums[v["umsatz"]]["betrag_cent"], v["wer"])
        n = (self.w / "2027-01" / "kanzlei" / "notiz.md").read_text(encoding="utf-8")
        for t in ("Platzhalter", "Telekom", "Stripe", "AMZN", "Beleg fehlt", "Reverse Charge", "Trinkgeld"):
            self.assertIn(t, n)

    def test_bilanz_rechnung_und_zahlung_gleichen_sich_aus(self):
        self.monat("buchungsweise=rechnung", "rechtsform=kapital")
        vs = self.vorgaenge()
        saldo = {}
        for v in vs:
            for z in v["zeilen"]:
                vz = 1 if z["sh"] == "S" else -1
                saldo[z["konto"]] = saldo.get(z["konto"], 0) + vz * z["cent"]
                saldo[z["gegenkonto"]] = saldo.get(z["gegenkonto"], 0) - vz * z["cent"]
        namen = {p["name"]: p["konto"] for p in json.loads((self.w / "personenkonten.json").read_text(encoding="utf-8")).values()}
        offen = {n: saldo[c] for n, c in namen.items() if saldo[c]}
        # Skonto 30 €, zwei unbezahlte Rechnungen; alles andere muss auf null stehen
        self.assertEqual(offen, {"Lena Beispiel Textbüro": -3000, "Studio Entwurf GbR": -71400, "Bäckerei Erfunden OHG": 119000})
        self.assertEqual(sum(saldo.values()), 0)
        r = next(v for v in vs if v["id"] == "R" + self.ids["scan_001"][1:])["zeilen"][0]
        self.assertEqual((r["konto"], r["sh"], r["gegenkonto"], r["bu"]), (namen["Nordlicht Coworking GmbH"], "H", "6310", "9"))
        r = next(v for v in vs if v["id"] == "R" + self.ids["RE-2027-001"][1:])["zeilen"][0]
        self.assertEqual((r["konto"][0], r["sh"], r["gegenkonto"], r["bu"]), ("1", "S", "4400", ""))
        self.assertTrue(any("Kanzlei fragen" in " ".join(v["fehlt"]) for v in vs))    # privat bei GmbH
        hotel = next(v for v in vs if v["id"] == "R" + self.ids["hotel"][1:])
        self.assertEqual(hotel["zeilen"][0]["gegenkonto"], "6660")

    def test_nichts_ohne_freigabe(self):
        self.monat()
        self.assertNotEqual(self.paket(ok=False).returncode, 0)
        self.cli("kontierung.py", "freigeben", "2027-01", "--klare")
        vs = {v["id"]: v for v in self.vorgaenge()}
        self.assertTrue(all(v["freigegeben"] == (v["status"] == "klar") for v in vs.values()))

    def test_freigabe_verfaellt_bei_aenderung(self):
        self.monat()
        self.cli("kontierung.py", "freigeben", "2027-01", "--alle")
        self.cli("belege.py", "angaben", self.ids["scan_001"], "--steuer", "7")
        v = next(v for v in self.vorgaenge() if v["wer"].startswith("Nordlicht"))
        self.assertTrue(v["freigabe_verfallen"] and not v["freigegeben"])

    def test_nichts_doppelt_exportieren(self):
        self.monat()
        self.cli("kontierung.py", "freigeben", "2027-01", "--klare")
        self.paket("--probe")
        a1 = json.loads(self.paket().stdout)["enthalten"]
        self.assertNotEqual(self.paket(ok=False).returncode, 0)
        self.cli("kontierung.py", "freigeben", "2027-01", "--alle")
        a2 = json.loads(self.paket().stdout)
        self.assertEqual(a1 + a2["enthalten"] + a2["nicht_enthalten"], len(self.vorgaenge()))
        self.assertTrue((self.w / "2027-01" / "kanzlei-2").is_dir())
        self.cli("datev.py", "verwerfen", "2027-01")
        self.assertEqual(json.loads(self.paket().stdout)["enthalten"], a2["enthalten"])

    def test_datev_wunsch_nur_einmal(self):
        self.monat()
        self.cli("kontierung.py", "freigeben", "2027-01", "--klare")
        self.assertNotIn("einmal_fragen", json.loads(self.paket("--probe").stdout))
        self.assertIn("thanisch.co/datev/skill", json.loads(self.paket().stdout)["einmal_fragen"])
        self.cli("datev.py", "verwerfen", "2027-01")
        self.assertNotIn("einmal_fragen", json.loads(self.paket().stdout))

    def test_regel_macht_klar(self):
        self.monat()
        st = lambda: next(v for v in self.vorgaenge() if v["wer"].startswith("Nordlicht"))
        self.assertEqual(st()["status"], "pruefen")
        self.cli("kontierung.py", "regel", "Nordlicht Coworking GmbH", "miete", "6315")
        self.assertEqual((st()["status"], st()["zeilen"][0]["gegenkonto"]), ("klar", "6315"))
        self.cli("belege.py", "angaben", self.ids["scan_001"], "--steuer", "0")
        self.assertIn("anders als sonst", " ".join(st()["pruefen"]))

    def test_fehlende_angaben_sperren(self):
        self.monat()
        idx = json.loads((self.w / "belege.json").read_text(encoding="utf-8"))
        for b in idx:
            if b["id"] == self.ids["scan_001"]:
                b.pop("steuer")
            if b["id"] == self.ids["trattoria"]:
                b["notiz"] = "Vorschlag aus Kalender. Anlass: x · Teilnehmer: y"
            if b["id"] == self.ids["RE-2027-001"]:
                b["steuer"] = [["rc-eu", 238000]]
        g.speichern(self.w / "belege.json", idx)
        self.cli("kontierung.py", "freigeben", "2027-01", "--alle")
        t = {v["wer"]: v for v in self.vorgaenge()}
        for wer, wort in (("Nordlicht Coworking GmbH", "Steuersatz"), ("TRATTORIA BEISPIEL", "nicht bestätigt"), ("Weberei Fiktiv GmbH", "USt-ID")):
            self.assertEqual((t[wer]["status"], t[wer]["freigegeben"]), ("offen", False), wer)
            self.assertIn(wort, " ".join(t[wer]["fehlt"]))

    def test_steuer_summe_muss_stimmen(self):
        self.monat()
        self.assertNotEqual(self.cli("belege.py", "angaben", self.ids["hotel"], "--steuer", "7:100+19:20", ok=False).returncode, 0)

    def test_laengere_sachkonten(self):
        self.monat("sachkontenlaenge=6", "bankkonten=giro=1800,karte=1810", "buchungsweise=rechnung")
        self.cli("kontierung.py", "freigeben", "2027-01", "--alle")
        self.paket()
        for z in self.zeilen(self.w / "2027-01" / "kanzlei" / "EXTF_Buchungsstapel_2027-01.csv"):
            self.assertIn((len(z["Konto"]), len(z["Gegenkonto (ohne BU-Schlüssel)"])), {(6, 6), (6, 7), (7, 6)})

    def test_nachzuegler_eigene_datei(self):
        self.monat("buchungsweise=rechnung")
        self.cli("belege.py", "ablegen", str(self.datei("alt.pdf", "alt")), "--datum", "2027-01-30", "--lieferant", "Nordlicht Coworking GmbH",
                 "--brutto", "11,90", "--steuer", "19", "--kategorie", "miete")
        (self.w / "bank" / "giro" / "feb.csv").write_text("Datum;Name;Verwendungszweck;Betrag\n03.02.2027;Nordlicht Coworking GmbH;x;-11,90\n", encoding="utf-8")
        self.cli("kontierung.py", "freigeben", "2027-02", "--alle")
        r = json.loads(self.cli("datev.py", "paket", "2027-02").stdout)
        self.assertEqual(sorted(r["dateien"]), ["EXTF_Buchungsstapel_2027-01.csv", "EXTF_Buchungsstapel_2027-02.csv"])

    def test_auslage(self):
        self.monat("buchungsweise=rechnung", "auslagen_an=Alex Beispiel")
        self.cli("belege.py", "ablegen", str(self.datei("bon.pdf", "bon")), "--datum", "2027-02-02", "--lieferant", "Buchladen Probe",
                 "--brutto", "26,00", "--steuer", "7", "--kategorie", "buecher")
        (self.w / "bank" / "giro" / "feb.csv").write_text("Datum;Name;Verwendungszweck;Betrag\n03.02.2027;Alex Beispiel;Buchladen Probe;-26,00\n", encoding="utf-8")
        vs = [v for v in self.vorgaenge("2027-02") if v["datum"] >= "2027-02"]
        self.assertEqual([(z["konto"], z["sh"], z["gegenkonto"], z["bu"]) for v in vs for z in v["zeilen"]], [("1800", "H", "6820", "8")])

    def test_reise(self):
        from datetime import datetime as D
        self.assertEqual(k.pauschale(D(2026, 5, 4, 16), D(2026, 5, 6, 18))[0], 5600)           # 14 + 28 + 14
        self.assertEqual(k.pauschale(D(2026, 5, 4, 16), D(2026, 5, 6, 18), f=2)[0], 4480)      # zwei Frühstücke
        self.assertEqual(k.pauschale(D(2026, 5, 4, 8), D(2026, 5, 4, 16))[0], 0)
        self.assertEqual(k.pauschale(D(2026, 5, 4, 8), D(2026, 5, 4, 16, 1))[0], 1400)
        self.cli("kontierung.py", "reise", "--beginn", "2027-01-19 08:00", "--ende", "2027-01-20 18:00", "--ziel", "Hamburg", "--zweck", "Workshop",
                 "--person", "Alex Beispiel", "--km", "100")
        self.assertEqual({(b["kategorie"], b["brutto_cent"]) for b in ts.b.index(self.w)}, {("reise-verpflegung", 2800), ("reise-fahrt", 3000)})

    def test_pruefung_findet_fehler(self):
        e = {**g.STANDARD, "skr": "04"}
        z = dict(cent=100, sh="H", konto="1800", gegenkonto="6300", bu="", sachverhalt="", ustid="", datum="2027-01-05", belegfeld1="A-1", text='x; "y" €', beleg="")
        self.assertEqual(datev.pruefen(datev.stapel(e, "2027-01", [z]).encode("cp1252")), [])
        for x in ({"cent": 0}, {"konto": "18"}, {"datum": "2027-02-05"}, {"belegfeld1": "a b"}):
            self.assertTrue(datev.pruefen(datev.stapel(e, "2027-01", [{**z, **x}]).encode("cp1252")), x)


if __name__ == "__main__":
    unittest.main()

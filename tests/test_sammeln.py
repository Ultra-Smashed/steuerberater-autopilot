"""python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
import shutil

HIER = Path(__file__).resolve().parent
S = HIER.parent / "skills" / "steuerberater-autopilot" / "scripts"
T = HIER / "testmonat"
sys.path.insert(0, str(S))
import abgleich as a  # noqa: E402
import belege as b  # noqa: E402
import gemeinsam as g  # noqa: E402

CII = """<rsm:CrossIndustryInvoice xmlns:rsm="r" xmlns:ram="a" xmlns:udt="u"><rsm:ExchangedDocument><ram:ID>X-1</ram:ID>
<ram:TypeCode>%s</ram:TypeCode><ram:IssueDateTime><udt:DateTimeString format="102">20270109</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument>
<rsm:SupplyChainTradeTransaction><ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>Muster AG</ram:Name></ram:SellerTradeParty></ram:ApplicableHeaderTradeAgreement>
<ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode><ram:SpecifiedTradeSettlementHeaderMonetarySummation>
<ram:GrandTotalAmount>119.00</ram:GrandTotalAmount></ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement></rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>"""
UBL = """<Invoice xmlns="i" xmlns:c="c"><c:ID>U-9</c:ID><c:IssueDate>2027-01-10</c:IssueDate><c:DocumentCurrencyCode>EUR</c:DocumentCurrencyCode>
<c:AccountingSupplierParty><c:Party><c:PartyLegalEntity><c:RegistrationName>Probe UG</c:RegistrationName></c:PartyLegalEntity></c:Party></c:AccountingSupplierParty>
<c:LegalMonetaryTotal><c:TaxInclusiveAmount currencyID="EUR">50.00</c:TaxInclusiveAmount></c:LegalMonetaryTotal></Invoice>"""


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.w = Path(self.tmp.name) / "Meine Buchhaltung"
        self.cli("belege.py", "einrichten", str(self.w), "eigene_konten=Kreditkartenabrechnung")

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, skript, *args, ok=True):
        r = subprocess.run([sys.executable, str(S / skript), *args], capture_output=True, text=True,
                           env={**os.environ, "BUCHHALTUNG": str(self.w)})
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def datei(self, name="x.pdf", inhalt="x"):
        p = Path(self.tmp.name) / name
        p.write_text(inhalt)
        return p

    def beleg(self, inhalt, **o):
        return b.ablegen(self.w, self.datei(inhalt=inhalt), {"datum": "2027-01-10", "lieferant": "Probe UG", "brutto": "10,00", **o})

    def bank(self, *zeilen, name="k.csv"):
        (self.w / "bank" / name).write_text("Datum;Name;Verwendungszweck;Betrag\n" + "\n".join(zeilen) + "\n", encoding="utf-8")


class Testmonat(Basis):
    def test_ganzer_monat(self):
        soll = json.loads((T / "soll.json").read_text(encoding="utf-8"))
        shutil.copytree(T / "bank", self.w / "bank", dirs_exist_ok=True)
        ids = {}
        for x in soll["belege"]:
            r = json.loads(self.cli("belege.py", "ablegen", str(T / "eingang" / x["datei"]), "--datum", x["datum"], "--lieferant", x["lieferant"],
                                    "--brutto", x["brutto"], "--nummer", x["nummer"], "--waehrung", x["waehrung"], "--art", x["art"]).stdout)
            self.assertEqual(r["ergebnis"], "abgelegt", x)
            ids[r["id"]] = x["datei"][:-4]
        res = json.loads(self.cli("abgleich.py", "monat", "2027-01").stdout)
        ist = json.loads((self.w / "2027-01" / "abgleich.json").read_text(encoding="utf-8"))
        zeige = lambda k, d, c, s, bel: (k, d, c, s, tuple(sorted(bel)))
        self.assertEqual(
            Counter(zeige(u["konto"], g.datum(u["datum"]).isoformat(), g.cent(u["betrag"]), u["status"], u["belege"]) for u in soll["umsaetze"]),
            Counter(zeige(u["konto"], u["datum"], u["betrag_cent"], u["status"], [ids[i] for i in u["belege"]]) for u in ist["umsaetze"]))
        self.assertEqual({ids[x["id"]] for x in ist["belege_ohne_zahlung_liste"]}, set(soll["belege_ohne_zahlung"]))
        self.assertEqual(res["warnungen"], [])
        offen = (self.w / "2027-01" / "offen.md").read_text(encoding="utf-8")
        for u in ist["umsaetze"]:
            self.assertEqual(u["id"] in offen, u["status"] != "klar")
        self.assertIn("Umbuchung", offen)
        self.assertIn("alle 16 belege", self.cli("belege.py", "pruefen").stdout.lower())


class Ablage(Basis):
    def test_doppelt_und_original(self):
        self.assertEqual(self.beleg("a", nummer="R1")["ergebnis"], "abgelegt")
        self.assertEqual(self.beleg("a", nummer="R1")["ergebnis"], "schon_da")
        self.assertEqual(self.beleg("b", nummer="R-1")["ergebnis"], "vielleicht_doppelt")
        self.assertEqual(self.beleg("c", nummer="R2")["ergebnis"], "abgelegt")
        self.assertEqual(self.beleg("d")["ergebnis"], "vielleicht_doppelt")
        self.assertEqual(self.beleg("d", trotzdem=True)["ergebnis"], "abgelegt")
        self.assertEqual(len(b.index(self.w)), 3)
        self.assertEqual(self.datei(inhalt="d").read_text(), "d")

    def test_name_bleibt_im_ordner(self):
        r = self.beleg("a", lieferant="../../etc/böse: Firma")
        p = (self.w / r["datei"]).resolve()
        self.assertEqual(p.parent, (self.w / "2027-01" / "belege").resolve())

    def test_pruefen_findet_aenderung(self):
        r = self.beleg("a")
        (self.w / r["datei"]).write_text("anders")
        self.assertEqual(self.cli("belege.py", "pruefen", ok=False).returncode, 1)

    def test_fehleingaben(self):
        for args in (["--brutto", "zehn", "--datum", "2027-01-01"], ["--brutto", "10", "--datum", "2027-02-30"]):
            self.assertNotEqual(self.cli("belege.py", "ablegen", str(self.datei()), "--lieferant", "X", *args, ok=False).returncode, 0)

    def test_beschaedigter_index_wird_nicht_ueberschrieben(self):
        (self.w / "belege.json").write_text("[kaputt")
        self.assertNotEqual(self.cli("belege.py", "ablegen", str(self.datei()), "--lieferant", "X", "--brutto", "1", "--datum", "2027-01-01", ok=False).returncode, 0)
        self.assertEqual((self.w / "belege.json").read_text(), "[kaputt")

    def test_e_rechnung(self):
        d = b.e_rechnung(self.datei("a.xml", CII % "380"))
        self.assertEqual((d["nummer"], d["datum"], d["lieferant"], d["brutto"], d["fehlt"]), ("X-1", "2027-01-09", "Muster AG", "119.00", []))
        self.assertEqual(b.e_rechnung(self.datei("a.xml", CII % "381"))["brutto"], "-119.00")
        d = b.e_rechnung(self.datei("u.xml", UBL))
        self.assertEqual((d["nummer"], d["datum"], d["lieferant"], d["brutto"]), ("U-9", "2027-01-10", "Probe UG", "50.00"))

    def test_merken(self):
        self.cli("belege.py", "merken", "mail:1", "mail:1")
        self.assertEqual(self.cli("belege.py", "neu", "mail:1", "mail:2").stdout.strip(), "mail:2")

    def test_eingang(self):
        (self.w / "eingang" / "a b.pdf").write_text("neu")
        self.assertIn("a b.pdf", self.cli("belege.py", "eingang").stdout)
        self.cli("belege.py", "merken", "datei:a b.pdf")
        self.assertEqual(self.cli("belege.py", "eingang").stdout, "")


class Abgleich(Basis):
    def status(self, m="2027-01"):
        a.monat(self.w, m)
        return json.loads((self.w / m / "abgleich.json").read_text(encoding="utf-8"))["umsaetze"]

    def test_abo_vormonat_zaehlt_nicht_als_klar(self):
        """Der Dezember-Beleg eines Abos darf die Januar-Lücke nicht still schließen."""
        self.beleg("dez", datum="2026-12-10", brutto="66,45", lieferant="Adobe")
        self.bank("10.01.2027;Adobe;Abo;-66,45")
        self.assertEqual(self.status()[0]["status"], "pruefen")
        self.bank("10.12.2026;Adobe;Abo;-66,45", "10.01.2027;Adobe;Abo;-66,45")
        self.assertEqual(self.status()[0]["status"], "fehlt")

    def test_beleg_nur_einmal(self):
        self.beleg("a")
        self.bank("10.01.2027;Probe UG;x;-10,00", "11.01.2027;Probe UG;y;-10,00")
        self.assertEqual(sorted(u["status"] for u in self.status()), ["fehlt", "klar"])

    def test_vorzeichen(self):
        self.beleg("a")
        self.bank("10.01.2027;Probe UG;Erstattung;10,00")
        self.assertEqual(self.status()[0]["status"], "fehlt")

    def test_entscheiden(self):
        self.bank("10.01.2027;Kiosk;x;-10,00")
        uid = self.status()[0]["id"]
        self.cli("abgleich.py", "entscheiden", uid, "privat")
        self.assertEqual(self.status()[0]["status"], "privat")
        self.cli("abgleich.py", "entscheiden", uid, "beleg", self.beleg("a")["id"])
        self.assertEqual(self.status()[0]["status"], "klar")
        self.cli("abgleich.py", "entscheiden", uid, "zuruecknehmen")
        self.assertNotEqual(self.cli("abgleich.py", "entscheiden", "U-gibtsnicht", "privat", ok=False).returncode, 0)

    def test_unlesbare_zeile_wird_gemeldet(self):
        self.bank("10.01.2027;A;x;-10,00", "kein Datum;B;y;-5,00")
        self.assertTrue(any("nicht lesbar" in x for x in a.monat(self.w, "2027-01")["warnungen"]))

    def test_leerer_monat_ist_nicht_fertig(self):
        self.assertTrue(a.monat(self.w, "2027-01")["warnungen"])

    def test_dkb_spalten(self):
        (self.w / "bank" / "dkb.csv").write_text(
            '"Girokonto";"DE00"\n\n"Buchungsdatum";"Wertstellung";"Status";"Zahlungspflichtige*r";"Zahlungsempfänger*in";"Verwendungszweck";"Betrag (€)"\n'
            '"05.01.27";"05.01.27";"Gebucht";"Ich";"Laden";"Kauf";"-1.234,50"\n"06.01.27";"06.01.27";"Gebucht";"Kunde";"Ich";"RE 1";"1.000"\n', encoding="utf-8")
        self.assertEqual([(u["betrag_cent"], u["name"]) for u in a.umsaetze(self.w)[0]], [(-123450, "Laden"), (100000, "Kunde")])

    def test_finom_und_anbieter(self):
        (self.w / "bank" / "f.csv").write_text("Buchungsdatum,Auftraggeber/Empfänger,Verwendungszweck,Betrag\n"
                                               "02.12.2026 08:37:54,Muster B.V.,\"Annual fee, Basic\",-84.00\n", encoding="utf-8")
        u = a.umsaetze(self.w)[0][0]
        self.assertEqual((u["datum"], u["betrag_cent"], u["name"], u["zweck"]), ("2026-12-02", -8400, "Muster B.V.", "Annual fee, Basic"))
        for t, n in {"AMAZON WEB SERVICES EMEA SARL": "AWS", "AMZN Mktp DE": "Amazon", "Google Workspace_x": "Google Workspace", "METAPAY*SUBS": "Meta", "OPENAI *CHATGPT": "ChatGPT", "OPENAI": "OpenAI", "Bäckerei": None}.items():
            self.assertEqual((g.anbieter_von(t) or {}).get("name"), n, t)

    def test_auslage(self):
        self.cli("belege.py", "einrichten", str(self.w), "auslagen_an=Alex Beispiel")
        self.bank("10.01.2027;Alex Beispiel;Buchladen Probe;-10,00")
        self.assertIn("Kassenbon ablegen: Buchladen Probe", self.status()[0]["tipp"])
        self.beleg("bon", datum="2027-01-08", lieferant="Buchladen Probe")
        self.assertEqual(self.status()[0]["status"], "klar")

    def test_zahlen(self):
        for t, c in {"1.234,56": 123456, "1,234.56": 123456, "-12,9": -1290, "12.90 EUR": 1290, "5,00-": -500, "": None, "abc": None, "0.125": 13}.items():
            self.assertEqual(g.cent(t), c, t)


if __name__ == "__main__":
    unittest.main()

"""Stripe, PayPal, Shopify, Lernen und Mahnungen. Alle Daten erfunden, Erwartungen von Hand gerechnet."""
import json
import unittest
from datetime import date, timedelta

import test_sammeln as ts
import gemeinsam as g
import kontierung as k
import mahnung

STRIPE = """automatic_payout_effective_at,automatic_payout_id,available_on,balance_transaction_id,created,currency,description,fee,gross,net,reporting_category,Country
2027-01-08 00:00:00,po_1,2027-01-08 00:00:00,txn_1,2027-01-04 10:00:00,eur,Kurs A,1.75,100.00,98.25,charge,DE
2027-01-08 00:00:00,po_1,2027-01-08 00:00:00,txn_2,2027-01-05 11:00:00,eur,Kurs B,3.25,200.00,196.75,charge,DE
2027-01-08 00:00:00,po_1,2027-01-08 00:00:00,txn_3,2027-01-06 12:00:00,eur,Erstattung,0.00,-100.00,-100.00,refund,DE
2027-01-08 00:00:00,po_1,2027-01-08 00:00:00,txn_4,2027-01-07 12:00:00,eur,Billing,0.00,-5.00,-5.00,fee,
2027-02-02 00:00:00,po_2,2027-02-02 00:00:00,txn_5,2027-01-29 09:00:00,eur,Kurs A,1.75,100.00,98.25,charge,FR
"""
PAYPAL = '''"Datum","Uhrzeit","Zeitzone","Beschreibung","Währung","Brutto ","Entgelt ","Netto","Guthaben","Transaktionscode","Absender E-Mail-Adresse","Name","Rechnungsnummer","Zugehöriger Transaktionscode"
"05.01.2027","10:00:00","Europe/Berlin","Website-Zahlung","EUR","50,00","-1,60","48,40","48,40","P1","x@example.com","Kunde Eins","",""
"06.01.2027","10:00:00","Europe/Berlin","Zahlung im Einzugsverfahren","EUR","-49,00","0,00","-49,00","-0,60","P2","x@example.com","Cloudnebel Software Ltd.","CN-88121",""
"06.01.2027","10:00:00","Europe/Berlin","Bankgutschrift auf PayPal-Konto","EUR","49,00","0,00","49,00","48,40","P3","","","","P2"
"08.01.2027","12:00:00","Europe/Berlin","Zahlung im Einzugsverfahren","USD","-120,00","0,00","-120,00","-120,00","P4","x@example.com","Pixelforge Inc.","",""
"08.01.2027","12:00:00","Europe/Berlin","Allgemeine Währungsumrechnung","EUR","-111,32","0,00","-111,32","-62,92","P5","","","","P4"
"08.01.2027","12:00:00","Europe/Berlin","Allgemeine Währungsumrechnung","USD","120,00","0,00","120,00","0,00","P6","","","","P4"
'''
SHOPIFY = """Transaction Date,Type,Order,Card Brand,Card Source,Payout Status,Payout Date,Payout ID,Available On,Amount,Fee,Net,Checkout,Payment Method Name,Presentment Amount,Presentment Currency,Currency
2027-01-10 11:00:00 +0100,charge,#1001,visa,online,paid,2027-01-13,77,2027-01-13,59.50,1.49,58.01,#1,card,59.50,EUR,EUR
2027-01-11 11:00:00 +0100,refund,#1000,visa,online,paid,2027-01-13,77,2027-01-13,10.00,0.00,10.00,#1,card,10.00,EUR,EUR
2027-01-30 11:00:00 +0100,charge,#1002,visa,online,pending,2027-02-03,,2027-02-03,30.00,1.00,29.00,#1,card,30.00,EUR,EUR
"""
SAETZE = ("verkaufssteuer=stripe=19,paypal=19,shopify=19", "gebuehrensteuer=stripe=rc-eu,paypal=0,shopify=rc-eu")


class Hilfen(ts.Basis):
    def start(self, *mehr):
        self.cli("belege.py", "einrichten", str(self.w), "skr=04", "startmonat=2027-01", *SAETZE, *mehr)

    def leg(self, name, text, ordner="bank"):
        (self.w / ordner / name).write_text(text, encoding="utf-8")

    def vs(self, m="2027-01"):
        return k.vorschlag(self.w, m)

    def export(self, m="2027-01"):
        self.cli("kontierung.py", "freigeben", m, "--alle")
        return json.loads(self.cli("datev.py", "paket", m).stdout)

    def zeilen(self, vs, wer):
        return [(z["datum"], z["cent"], z["sh"], z["konto"], z["gegenkonto"], z["bu"], z["sachverhalt"]) for v in vs if v["wer"] == wer for z in v["zeilen"]]


class Anbieter(Hilfen):
    def test_stripe(self):
        self.start()
        self.leg("stripe.csv", STRIPE)
        self.bank("08.01.2027;Stripe Technology Europe;STRIPE X1;190,00", "02.02.2027;Stripe Technology Europe;STRIPE X2;98,25")
        vs = self.vs()
        self.assertEqual(self.zeilen(vs, "Stripe Verkäufe 19 %"), [("2027-01-05", 30000, "S", "1830", "4400", "", "")])
        self.assertEqual(self.zeilen(vs, "Stripe Erstattungen 19 %"), [("2027-01-06", 10000, "H", "1830", "4400", "", "")])
        self.assertEqual(self.zeilen(vs, "Stripe Gebühren"), [("2027-01-29", 1175, "H", "1830", "6855", "94", "7")])   # 1,75+3,25+5,00+1,75
        self.assertIn("verkaufsart", " ".join(next(v for v in vs if v["wer"] == "Stripe Verkäufe FR")["fehlt"]))
        # Auszahlung: Stripe an Geldtransit, Geldtransit an Bank
        t = [(z["konto"], z["sh"], z["gegenkonto"], z["cent"]) for v in vs for z in v["zeilen"] if z["gegenkonto"] == "1460"]
        self.assertEqual(sorted(t), [("1800", "S", "1460", 19000), ("1830", "H", "1460", 19000)])
        # Stand des Stripe-Kontos: nur der französische Verkauf fehlt noch, 300 - 100 - 11,75 - 190 = -1,75
        self.assertEqual(sum((1 if z["sh"] == "S" else -1) * z["cent"] for v in vs for z in v["zeilen"] if z["konto"] == "1830"), -175)
        r = ts.a.monat(self.w, "2027-01")
        self.assertEqual((r["fehlt"], r["pruefen"], r["warnungen"]), (0, 0, r["warnungen"]))
        self.assertIn("| Stripe | 3 | 400,00 € | -100,00 € | 11,75 € |", (self.w / "2027-01" / "offen.md").read_text(encoding="utf-8"))

    def test_auszahlung_weicht_ab(self):
        self.start()
        self.leg("stripe.csv", STRIPE)
        self.bank("08.01.2027;Stripe Technology Europe;STRIPE X1;250,00")
        x = [v for v in self.vs() if v["zeilen"] and v["zeilen"][0]["gegenkonto"] == "1460"]
        self.assertEqual([v["betrag"] for v in x], [25000, 25000])        # der Bankbetrag zählt, Transit geht auf
        self.assertTrue(all("Fehlen Zahlungen" in " ".join(v["pruefen"]) for v in x))

    def test_ohne_steuersatz_offen(self):
        self.cli("belege.py", "einrichten", str(self.w), "skr=04", "startmonat=2027-01")
        self.leg("stripe.csv", STRIPE)
        s = [v for v in self.vs() if v["art"] == "Sammelbuchung"]
        self.assertEqual({v["status"] for v in s}, {"offen"})
        self.assertEqual(sum(len(v["zeilen"]) for v in s), 0)

    def test_paypal(self):
        self.start()
        self.leg("pp.csv", PAYPAL)
        self.leg("pp_nochmal.csv", PAYPAL)                                 # überlappende Exporte
        self.bank("08.01.2027;PayPal Europe S.a.r.l.;Einkauf;-49,00")
        for n, (d, l, br, wg, st) in enumerate((("2027-01-05", "Cloudnebel Software Ltd.", "49,00", "EUR", "rc-eu"), ("2027-01-07", "Pixelforge Inc.", "120,00", "USD", "rc-drittland"))):
            self.beleg(str(n), datum=d, lieferant=l, brutto=br, waehrung=wg, steuer=st, kategorie="software")
        vs = self.vs()
        self.assertEqual(self.zeilen(vs, "PayPal Verkäufe 19 %"), [("2027-01-05", 5000, "S", "1820", "4400", "", "")])
        self.assertEqual(self.zeilen(vs, "PayPal Gebühren"), [("2027-01-05", 160, "H", "1820", "6855", "", "")])
        self.assertEqual(self.zeilen(vs, "Cloudnebel Software Ltd."), [("2027-01-06", 4900, "H", "1820", "6837", "94", "7")])
        self.assertEqual(self.zeilen(vs, "Pixelforge Inc."), [("2027-01-08", 11132, "H", "1820", "6837", "94", "1")])
        self.assertEqual(sum(z["cent"] for v in vs for z in v["zeilen"] if z["gegenkonto"] == "1460"), 9800)
        self.assertEqual(len(vs), 6)

    def test_paypal_englisch_und_mehrdeutig(self):
        en = 'Date,Time,TimeZone,Name,Type,Status,Currency,Gross,Fee,Net,Transaction ID,Reference Txn ID,Balance Impact\n'
        self.leg("a.csv", en + "1/5/2027,1,CET,A,Website Payment,Completed,EUR,50.00,-1.60,48.40,E1,,Credit\n1/31/2027,1,CET,A,Website Payment,Pending,EUR,9.00,0,9.00,E2,,Memo\n")
        self.assertEqual([(u["datum"], u["betrag_cent"], u["gebuehr_cent"]) for u in ts.a.umsaetze(self.w)[0]], [("2027-01-05", 5000, 160)])
        self.leg("a.csv", en + "1/5/2027,1,CET,A,Website Payment,Completed,EUR,50.00,-1.60,48.40,E1,,Credit\n")
        self.assertIn("nicht eindeutig", self.cli("abgleich.py", "umsaetze", ok=False).stderr)

    def test_shopify(self):
        self.start()
        self.leg("shop.csv", SHOPIFY)
        self.bank("13.01.2027;Shopify International;Payout;48,01")
        vs = self.vs()
        self.assertEqual(self.zeilen(vs, "Shopify Verkäufe 19 %"), [("2027-01-30", 8950, "S", "1840", "4400", "", "")])
        self.assertEqual(self.zeilen(vs, "Shopify Erstattungen 19 %"), [("2027-01-11", 1000, "H", "1840", "4400", "", "")])
        self.assertEqual(self.zeilen(vs, "Shopify Gebühren"), [("2027-01-30", 249, "H", "1840", "6855", "94", "7")])
        self.assertEqual({v["status"] for v in vs if v["zeilen"][0]["gegenkonto"] == "1460"}, {"klar"})
        self.assertIn("Land der Kunden", " ".join(next(v for v in vs if v["wer"] == "Shopify Verkäufe 19 %")["pruefen"]))

    def test_rechnung_ueber_stripe_bezahlt(self):
        self.start("buchungsweise=rechnung")
        self.leg("stripe.csv", STRIPE.replace("Kurs A,1.75,100.00,98.25,charge,DE", "Zahlung RE-2027-9,1.75,100.00,98.25,charge,DE"))
        self.beleg("r", lieferant="Kunde Fern AG", brutto="100,00", datum="2027-01-03", nummer="RE-2027-9", art="ausgang", steuer="19")
        self.beleg("fremd", lieferant="Andere GmbH", brutto="200,00", datum="2027-01-04", nummer="RE-2027-8", art="ausgang", steuer="19")
        vs = self.vs()
        self.assertEqual(self.zeilen(vs, "Stripe Verkäufe 19 %")[0][1], 20000)   # der gleiche Betrag allein reicht nicht
        z = [v for v in vs if v["art"] == "Zahlungsanbieter" and v["belege"]]
        self.assertEqual([(v["betrag"], v["zeilen"][0]["konto"]) for v in z], [(10000, "1830")])

    def test_gebuehrenrechnung_nicht_doppelt(self):
        self.start("buchungsweise=rechnung", "rechtsform=kapital")
        self.leg("stripe.csv", STRIPE)
        bid = self.beleg("gr", lieferant="Stripe Payments Europe", brutto="11,75", datum="2027-02-01", steuer="rc-eu")["id"]
        v = next(v for v in self.vs() if v["wer"] == "Stripe Gebühren")
        self.assertEqual((v["belege"], v["status"]), ([bid], "sonderfall"))
        self.assertFalse([v for v in self.vs("2027-02") if v["art"] == "Beleg"])

    def test_nachzuegler_nicht_doppelt(self):
        self.start()
        self.leg("stripe.csv", STRIPE)
        self.export()
        self.assertTrue(list((self.w / "2027-01" / "kanzlei" / "belege").glob("*stripe_verkauf_*.csv")))
        neu = "2027-02-02 00:00:00,po_2,2027-02-02 00:00:00,txn_6,2027-01-30 09:00:00,eur,Kurs A,1.75,100.00,98.25,charge,DE\n"
        self.leg("stripe2.csv", STRIPE + neu)
        v1 = [v for v in self.vs() if v["wer"] == "Stripe Verkäufe 19 %"]
        self.assertEqual(sorted(v["betrag"] for v in v1), [10000, 30000])
        v2 = [v for v in self.vs("2027-02") if v["wer"] == "Stripe Verkäufe 19 %"]
        self.assertEqual([(v["betrag"], v["datum"]) for v in v2], [(10000, "2027-01-30")])
        r = self.export("2027-02")
        self.assertEqual((r["seit_export_geaendert"], "EXTF_Buchungsstapel_2027-01.csv" in r["dateien"]), ([], True))
        self.assertEqual([v for v in self.vs("2027-02") if v["wer"] == "Stripe Verkäufe 19 %"], [])
        # eine spät abgelegte Rechnung holt den übergebenen Verkauf nicht zurück
        self.beleg("spaet", lieferant="Kurs Kunde", brutto="200,00", datum="2027-01-05", nummer="Kurs B", art="ausgang", steuer="19")
        self.assertIn(30000, [v["betrag"] for v in self.vs() if v["wer"] == "Stripe Verkäufe 19 %"])

    def test_zusammenfassung_abgelehnt(self):
        self.leg("s.csv", "reporting_category,currency,count,gross,fee,net\ncharge,eur,2,300.00,5.00,295.00\n")
        self.assertIn("Itemized", self.cli("abgleich.py", "umsaetze", ok=False).stderr)


BESTELLUNGEN = """Name,Email,Financial Status,Currency,Subtotal,Shipping,Taxes,Total,Lineitem quantity,Lineitem name,Billing Country,Shipping Country,Id,Payment References,Tax 1 Name,Tax 1 Value,Tax 2 Name,Tax 2 Value
#1001,a@example.com,paid,EUR,58.30,0.00,8.30,58.30,1,Buch,DE,DE,9001,,DE MwSt 19%,7.60,DE MwSt 7%,0.70
#1001,a@example.com,,,,,,,1,Tasse,,,,,,,,
#1002,b@example.com,paid,EUR,24.00,0.00,4.00,24.00,1,Tasse,FR,FR,9002,,FR TVA 20%,4.00,,
#1003,c@example.com,paid,EUR,50.00,0.00,0.00,50.00,1,Tasse,CH,CH,9003,,,,,
#1004,d@example.com,paid,EUR,11.90,0.00,1.90,11.90,1,Tasse,FR,FR,9004,,DE MwSt 19%,1.90,,
"""
SHOP_KOPF = SHOPIFY.split("\n")[0] + "\n"


class Steuerfaelle(Hilfen):
    def shop(self, *zeilen):
        self.leg("shop.csv", SHOP_KOPF + "".join(f"2027-01-{t} 11:00:00 +0100,{typ},{nr},visa,online,pending,,,,{b},0.00,{b},#1,card,{b},EUR,EUR\n" for t, typ, nr, b in zeilen))

    def wer(self, m="2027-01"):
        return {v["wer"]: v for v in self.vs(m)}

    def konten(self, v):
        return [(z["cent"], z["sh"], z["gegenkonto"], z["bu"], z["ustid"], z.get("eu_satz", "")) for z in v["zeilen"]]

    def test_bestellexport_mischt_saetze_und_laender(self):
        self.start("verkaufsart=shopify=ware", "oss=ja")
        self.leg("orders.csv", BESTELLUNGEN, "verkaeufe")
        self.shop(("04", "charge", "#1001", "58.30"), ("05", "charge", "#1002", "24.00"), ("06", "charge", "#1003", "50.00"),
                  ("07", "charge", "#1004", "11.90"), ("08", "refund", "#1001", "-5.00"), ("09", "refund", "#1002", "-24.00"))
        x = self.wer()
        self.assertEqual(self.konten(x["Shopify Verkäufe 19 %"]), [(4760, "S", "4400", "", "", "")])     # 7,60 Steuer
        self.assertEqual(self.konten(x["Shopify Verkäufe 7 %"]), [(1070, "S", "4300", "", "", "")])      # 0,70 Steuer
        self.assertEqual(self.konten(x["Shopify Verkäufe OSS FR 20 %"]), [(2400, "S", "4320", "240", "FR", "20,00")])
        self.assertEqual(self.konten(x["Shopify Erstattungen OSS FR 20 %"]), [(2400, "H", "4320", "240", "FR", "20,00")])
        self.assertEqual(self.konten(x["Shopify Verkäufe Drittland Ausfuhr"]), [(5000, "S", "4120", "", "", "")])
        self.assertIn("hat 19 % für FR berechnet", " ".join(x["Shopify Verkäufe EU FR"]["fehlt"]))
        self.assertIn("Teilbetrag", " ".join(x["Shopify Erstattungen"]["fehlt"]))
        self.export()
        from test_buchen import Buchen
        z = Buchen.zeilen(self, self.w / "2027-01" / "kanzlei" / "EXTF_Buchungsstapel_2027-01.csv")
        self.assertIn(("4320", "240", "FR", "20,00"), [(r["Gegenkonto (ohne BU-Schlüssel)"], r["BU-Schlüssel"], r["EU-Land u. UStID (Bestimmung)"], r["EU-Steuersatz (Bestimmung)"]) for r in z])

    def test_eu_je_einstellung(self):
        self.leg("stripe.csv", STRIPE)
        self.start("verkaufsart=stripe=digital")
        self.assertIn("oss=ja oder nein", " ".join(self.wer()["Stripe Verkäufe EU FR"]["fehlt"]))
        self.start("verkaufsart=stripe=digital", "oss=nein")
        self.assertEqual(self.konten(self.wer()["Stripe Verkäufe EU 19 %"]), [(10000, "S", "4400", "", "", "")])
        self.start("verkaufsart=stripe=digital", "oss=ja")
        v = self.wer()["Stripe Verkäufe OSS FR 20 %"]
        self.assertEqual((self.konten(v), v["status"]), ([(10000, "S", "4331", "280", "FR", "20,00")], "pruefen"))
        self.assertIn("angenommen", " ".join(v["pruefen"]))

    def test_schwelle(self):
        self.start("verkaufsart=stripe=digital", "oss=nein")
        self.leg("stripe.csv", STRIPE.replace("1.75,100.00,98.25,charge,FR", "1.75,11900.00,11898.25,charge,FR"))   # genau 10.000 netto
        self.assertIn("bald", " ".join(self.wer()["Stripe Verkäufe EU 19 %"]["pruefen"]))
        self.leg("stripe.csv", STRIPE.replace("1.75,100.00,98.25,charge,FR", "1.75,11912.00,11910.25,charge,FR"))
        self.assertIn("über der Schwelle", " ".join(self.wer()["Stripe Verkäufe EU FR"]["fehlt"]))

    def test_eigene_liste_und_produktwort(self):
        self.start("produktsteuer=Kurs B=7")
        self.leg("liste.csv", "Nummer;Land;Satz;Brutto\ntxn_1;DE;19;89,30\ntxn_1;DE;7;10,70\n", "verkaeufe")
        self.leg("stripe.csv", STRIPE)
        x = self.wer()
        self.assertEqual(x["Stripe Verkäufe 19 %"]["betrag"], 8930)
        self.assertEqual(x["Stripe Verkäufe 7 %"]["betrag"], 21070)          # 10,70 aus der Liste, 200 über das Wort

    def test_fremdwaehrung_guthaben(self):
        z = lambda *a: ",".join(f'"{x}"' for x in a) + "\n"
        kopf = PAYPAL.split("\n")[0].replace('"Rechnungsnummer"', '"Rechnungsnummer","Ländervorwahl"') + "\n"
        t = kopf + z("05.01.2027", "10:00", "CET", "Website-Zahlung", "USD", "100,00", "-4,00", "96,00", "96,00", "U1", "", "Jane", "", "US", "")
        t += z("20.01.2027", "09:00", "CET", "Allgemeine Währungsumrechnung", "USD", "-96,00", "0,00", "-96,00", "0", "U2", "", "", "", "", "")
        t += z("20.01.2027", "09:00", "CET", "Allgemeine Währungsumrechnung", "EUR", "80,00", "0,00", "80,00", "80", "U3", "", "", "", "", "")
        self.start("verkaufsart=paypal=digital")
        self.leg("pp.csv", t)
        self.assertTrue(all("Umrechnungskurs USD für 2027-01" in " ".join(v["fehlt"]) for v in self.vs()))
        self.cli("kontierung.py", "kurs", "2027-01", "USD", "1,25")
        x = self.wer()
        self.assertEqual(self.konten(x["PayPal Verkäufe Drittland digital (USD)"]), [(8000, "S", "4338", "", "", "")])
        self.assertEqual(self.konten(x["PayPal Gebühren (USD)"]), [(320, "H", "6855", "", "", "")])
        self.assertEqual(self.konten(x["PayPal Währungstausch"]), [(320, "S", "4840", "", "", "")])     # 80,00 statt 76,80
        # Stand PayPal in Euro = echtes Euroguthaben
        self.assertEqual(sum((1 if y["sh"] == "S" else -1) * y["cent"] for v in x.values() for y in v["zeilen"]), 8000)
        f = next((self.w / "2027-01" / "zahlungsanbieter").glob("*verkauf*")).read_text(encoding="utf-8-sig")
        self.assertIn("05.01.2027;U1;80,00;100,00;USD;US", "\n".join(f.splitlines()))

    def test_uebergebenes_bleibt_trotz_neuer_einstellung(self):
        self.start("verkaufsart=stripe=digital", "oss=nein")
        self.leg("stripe.csv", STRIPE)
        self.export()
        self.start("verkaufsart=stripe=digital", "oss=ja")
        self.assertFalse([w for w in self.wer() if "OSS" in w])
        self.leg("s2.csv", STRIPE + "2027-02-02 00:00:00,po_2,2027-02-02 00:00:00,txn_7,2027-01-30 09:00:00,eur,Kurs A,1.75,100.00,98.25,charge,DE\n")
        self.assertEqual(len(self.export()["seit_export_geaendert"]), 1)

    def test_eigene_rechnungen_ware(self):
        self.start("buchungsweise=rechnung")
        self.beleg("ig", lieferant="Firma Wien GmbH", brutto="500,00", art="ausgang", steuer="ig-lieferung", nummer="A1")
        self.beleg("ex", lieferant="Zürich AG", brutto="300,00", art="ausgang", steuer="ausfuhr", nummer="A2")
        x = self.wer()
        self.assertIn("USt-ID", " ".join(x["Firma Wien GmbH"]["fehlt"]))
        self.assertEqual(self.konten(x["Zürich AG"])[0][2], "4120")


class Kleinunternehmer(Hilfen):
    def start(self, *mehr):
        self.cli("belege.py", "einrichten", str(self.w), "skr=04", "startmonat=2027-01", "kleinunternehmer=ja", "gebuehrensteuer=stripe=rc-eu", *mehr)

    def wer(self, m="2027-01"):
        return {v["wer"]: v for v in self.vs(m)}

    def rechnung(self, wer, betrag, tag="05", steuer="0"):
        self.beleg(wer, lieferant=wer, brutto=betrag, datum=f"2027-01-{tag}", nummer="R" + wer[:5], art="ausgang", steuer=steuer)

    def stand(self):
        return json.loads(self.cli("kontierung.py", "umsatzgrenze").stdout)

    def test_einnahmen_und_ausgaben(self):
        self.start("vorjahresumsatz=18.500")
        self.leg("stripe.csv", STRIPE)
        self.rechnung("Alpha AG", "1.000,00")
        self.rechnung("Falsch GmbH", "119,00", steuer="19")
        self.rechnung("Wien GmbH", "200,00", steuer="rc-eu")
        self.beleg("tool", lieferant="Werkzeug Ltd", brutto="50,00", datum="2027-01-06", steuer="rc-eu", kategorie="software")
        self.beleg("miete", lieferant="Raum KG", brutto="119,00", datum="2027-01-06", steuer="19", kategorie="miete")
        self.bank(*(f"07.01.2027;{n};R{n[:5]};{b}" for n, b in (("Alpha AG", "1000,00"), ("Falsch GmbH", "119,00"), ("Wien GmbH", "200,00"),
                                                                 ("Werkzeug Ltd", "-50,00"), ("Raum KG", "-119,00"))))
        x = self.wer()
        k_ = lambda n: [(z["cent"], z["sh"], z["gegenkonto"], z["bu"]) for z in x[n]["zeilen"]]
        self.assertEqual(k_("Alpha AG"), [(100000, "S", "4184", "")])
        self.assertEqual(k_("Raum KG"), [(11900, "H", "6310", "")])
        self.assertEqual(k_("Werkzeug Ltd"), [(5000, "H", "6837", "95")])
        self.assertEqual(k_("Stripe Verkäufe"), [(30000, "S", "4184", "")])
        self.assertEqual(k_("Stripe Erstattungen"), [(10000, "H", "4184", "")])
        self.assertEqual(k_("Stripe Gebühren"), [(1175, "H", "6855", "95")])
        self.assertIn("Umsatzsteuer", " ".join(x["Falsch GmbH"]["fehlt"]))
        for n in ("Wien GmbH", "Stripe Verkäufe FR"):
            self.assertEqual((x[n]["status"], x[n]["zeilen"]), ("offen", []))
        # 1.000 + 119 + 200 aus Rechnungen, 300 + 100 - 100 über Stripe
        s = self.stand()
        self.assertEqual((s["einnahmen"], s["grenze"], s["hinweise"]), ("1.619,00 €", "100.000,00 €", []))
        self.export()
        self.assertIn("Kleinunternehmer (§ 19 UStG).** Einnahmen 2027 bisher 1.619,00 €", (self.w / "2027-01" / "kanzlei" / "notiz.md").read_text(encoding="utf-8"))

    def drei(self):
        for n, b, t in (("Alpha AG", "24.000,00", "05"), ("Beta AG", "1.000,00", "06"), ("Gamma AG", "10,00", "07")):
            self.rechnung(n, b, t)
        self.bank("08.01.2027;Alpha AG;RAlpha;24000,00", "09.01.2027;Beta AG;RBeta;1000,00", "10.01.2027;Gamma AG;RGamma;10,00")

    def test_gruendungsjahr_grenze(self):
        self.start("gruendungsjahr=2027")
        self.drei()
        x = self.wer()
        self.assertEqual([bool(x[n]["zeilen"]) for n in ("Alpha AG", "Beta AG", "Gamma AG")], [True, True, False])   # genau 25.000 ist noch erlaubt
        self.assertIn("überschritten", " ".join(x["Gamma AG"]["fehlt"]))

    def test_laufendes_jahr(self):
        self.start("vorjahresumsatz=20000")
        self.drei()
        self.assertTrue(all(v["zeilen"] for v in self.wer().values()))
        self.assertIn("Ab 1. Januar 2028", " ".join(self.stand()["hinweise"]))
        self.start("umsatz_vor_start=75000")
        self.assertIn("überschritten", " ".join(self.wer()["Gamma AG"]["fehlt"]))

    def test_vorjahr(self):
        self.start("vorjahresumsatz=25000,01")
        self.drei()
        self.assertFalse(any(v["zeilen"] for v in self.wer().values()))
        self.start("vorjahresumsatz=")
        self.assertIn("2026 unbekannt", " ".join(self.stand()["hinweise"]))

    def test_stripe_ueber_der_grenze_getrennt(self):
        self.start("gruendungsjahr=2027", "umsatz_vor_start=24.850")
        self.leg("stripe.csv", STRIPE)
        x = self.wer()
        self.assertEqual(x["Stripe Verkäufe"]["betrag"], 10000)                 # 24.950
        self.assertEqual((x["Stripe Verkäufe über der Grenze"]["betrag"], x["Stripe Verkäufe über der Grenze"]["zeilen"]), (20000, []))


class Lernen(Hilfen):
    def test_kanzlei_korrigiert(self):
        self.start("buchungsweise=rechnung", "rechtsform=kapital")
        for i, (l, kat, st) in enumerate((("Alpha Tools GmbH", "software", "19"), ("Beta Raum GmbH", "miete", "19"), ("Gamma Druck GmbH", "werbung", "19"), ("Delta Text", "fremdleistung", "0"))):
            self.beleg(str(i), lieferant=l, brutto=f"{100 + i},00", nummer=f"N{i}", steuer=st, kategorie=kat)
        self.export()
        p = self.w / "2027-01" / "kanzlei" / "EXTF_Buchungsstapel_2027-01.csv"
        pers = {x["name"]: x["konto"] for x in g.laden(self.w / "personenkonten.json", {}).values()}
        z = p.read_bytes().decode("cp1252").split("\r\n")
        for i, t in enumerate(z):
            if '"N0"' in t:
                z[i] = t.replace(";6837;", ";6815;")                                   # bekanntes Konto
            if '"N1"' in t:                                                             # unbekanntes Konto, Seiten getauscht
                z[i] = t.replace('"H"', '"S"').replace(f";{pers['Beta Raum GmbH']};6310;", f";6999;{pers['Beta Raum GmbH']};")
            if '"N2"' in t:
                z[i] = t.replace(pers["Gamma Druck GmbH"], "70500").replace('"9"', '"8"')
        q = self.w / "zurueck.csv"
        q.write_bytes("\r\n".join(z).encode("cp1252"))
        r = self.cli("kontierung.py", "lernen", str(q)).stdout
        for t in ("4 Buchungen verglichen: 1 unverändert, 0 nicht", 'regel "Alpha Tools GmbH" buero\n', 'regel "Beta Raum GmbH" miete 6999',
                  'personenkonto "Gamma Druck GmbH" 70500', "Steuerschlüssel 8 statt 9"):
            self.assertIn(t, r)
        self.assertFalse((self.w / "regeln.json").exists())                             # nur Vorschläge

    def test_aus_freigaben(self):
        self.start()
        for i in range(2):
            self.beleg(str(i), lieferant="Alpha Tools GmbH", brutto=f"{100 + i},00", steuer="19", kategorie="software")
        self.bank("11.01.2027;Alpha Tools GmbH;x;-100,00", "12.01.2027;Alpha Tools GmbH;x;-101,00")
        self.vs()
        self.assertIn("0 neue Regeln", self.cli("kontierung.py", "lernen").stdout)
        self.cli("kontierung.py", "freigeben", "2027-01", "--alle")
        self.assertIn('regel "alpha tools" software', self.cli("kontierung.py", "lernen").stdout)


class Mahnen(ts.Basis):
    def lage(self, heute="2027-03-10"):
        s = mahnung.stand(self.w, date.fromisoformat(heute))
        return s, {x["kunde"]: x for x in s["offen"]}

    def r(self, wer, betrag, d="2027-02-01", **o):
        return self.beleg(wer, lieferant=wer, brutto=betrag, datum=d, nummer="RE-" + wer[:3], art="ausgang", **o)["id"]

    def test_offen_und_stufen(self):
        self.r("Bezahlt AG", "100,00")
        i = self.r("Saumselig GmbH", "200,00", faellig="2027-02-11")
        self.r("Teilweise KG", "300,00")
        self.r("Neu OHG", "400,00", d="2027-03-05")
        self.bank("05.01.2027;X;x;-1,00", "10.02.2027;Bezahlt AG;RE-Bez;100,00", "20.02.2027;Teilweise KG;Abschlag;150,00", "09.03.2027;X;x;-1,00")
        s, x = self.lage()
        self.assertTrue(s["kontostand_aktuell"])
        self.assertEqual(set(x), {"Saumselig GmbH", "Teilweise KG", "Neu OHG"})
        self.assertEqual((x["Saumselig GmbH"]["naechster_schritt"], x["Saumselig GmbH"]["tage_ueberfaellig"]), ("Zahlungserinnerung", 27))
        self.assertEqual((x["Neu OHG"]["naechster_schritt"], x["Neu OHG"]["faellig"], x["Neu OHG"]["faellig_angenommen"]), ("", "2027-03-19", True))
        self.assertEqual(x["Teilweise KG"]["naechster_schritt"], "")
        self.assertIn("Teilzahlung", x["Teilweise KG"]["vorher_klaeren"][0])
        self.cli("mahnung.py", "gesendet", i, "1", "2027-03-05")
        self.assertEqual(self.lage()[1]["Saumselig GmbH"]["naechster_schritt"], "")
        self.assertEqual(self.lage("2027-03-15")[1]["Saumselig GmbH"]["naechster_schritt"], "Mahnung")
        self.cli("mahnung.py", "ruhen", i, "Ratenzahlung")
        self.assertIn("ruht", self.lage("2027-03-15")[1]["Saumselig GmbH"]["vorher_klaeren"][0])

    def test_alter_export_sperrt(self):
        self.r("Saumselig GmbH", "200,00", d=(date.today() - timedelta(days=60)).isoformat())
        alt = date.today() - timedelta(days=20)
        self.bank(f"{date.today() - timedelta(days=90):%d.%m.%Y};X;x;-1,00", f"{alt:%d.%m.%Y};X;x;-1,00")
        s = json.loads(self.cli("mahnung.py", "offen").stdout)
        self.assertIn("neu exportieren", s["warnung"])
        self.assertEqual([x["naechster_schritt"] for x in s["offen"]], [""])

    def test_zinsen(self):
        # 1.000 €, 1.6. bis 10.7.2026: 30 Tage zu 10,27 % + 10 Tage zu 10,52 % = 8,441 + 2,882 = 11,32 €
        self.assertEqual(mahnung.zinsen(100000, date(2026, 6, 1), date(2026, 7, 10), "firma")[0], 1132)
        self.assertEqual(mahnung.zinsen(100000, date(2026, 6, 1), date(2026, 6, 30), "privat")[0], 515)
        with self.assertRaises(SystemExit):
            mahnung.zinsen(100000, date(2030, 1, 1), date(2030, 1, 2), "firma")


if __name__ == "__main__":
    unittest.main()

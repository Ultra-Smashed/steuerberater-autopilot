#!/usr/bin/env python3
"""Baut den Testmonat (Januar 2027). Alle Firmen, Personen und Beträge sind erfunden.
Aufruf: python3 erzeugen.py  (braucht reportlab; die fertigen Dateien liegen schon im Repo)"""
import json
from pathlib import Path
from reportlab.lib.pagesizes import A5
from reportlab.pdfgen import canvas

H = Path(__file__).resolve().parent
# Datei, Datum, Anbieter/Kunde, Nummer, Brutto, Währung, Art, USt-Text, Leistung
B = [
 ("scan_001", "2027-01-04", "Nordlicht Coworking GmbH", "NC-2027-0113", "297,50", "EUR", "eingang", "19 % USt 47,50", "Schreibtisch Januar"),
 ("invoice-88121", "2027-01-05", "Cloudnebel Software Ltd., Dublin", "CN-88121", "49,00", "EUR", "eingang", "Reverse charge, 0 % VAT", "Team plan January"),
 ("receipt_usd", "2027-01-07", "Pixelforge Inc., Austin", "PF-55210", "120,00", "USD", "eingang", "No VAT", "Render credits"),
 ("trattoria", "2027-01-12", "Trattoria Beispiel", "4711", "86,40", "EUR", "eingang", "Brutto 19 %: 36,40 - Brutto 7 %: 50,00", "Speisen und Getränke, Trinkgeld 8,60"),
 ("kamera", "2027-01-14", "Fotohaus Muster KG", "FM-20931", "2.499,00", "EUR", "eingang", "19 % USt 399,00", "Kamera Modell X"),
 ("druck_a", "2027-01-08", "Druckerei Probe GmbH", "DP-3301", "119,00", "EUR", "eingang", "19 % USt 19,00", "Flyer"),
 ("druck_b", "2027-01-15", "Druckerei Probe GmbH", "DP-3322", "59,50", "EUR", "eingang", "19 % USt 9,50", "Visitenkarten"),
 ("texterin", "2027-01-11", "Lena Beispiel Textbüro", "2027-03", "1.000,00", "EUR", "eingang", "Kleinunternehmerin, keine USt", "Texte Webseite"),
 ("hotel", "2027-01-20", "Hotel Musterhof", "HM-778", "214,00", "EUR", "eingang", "Brutto 7 %: 193,00 - Brutto 19 %: 21,00", "1 Nacht mit Frühstück"),
 ("bahn", "2027-01-19", "Musterbahn AG", "MB-90017263", "89,90", "EUR", "eingang", "7 % USt 5,88", "Köln - Hamburg"),
 ("gutschrift_druck", "2027-01-22", "Druckerei Probe GmbH", "DP-G-017", "-23,80", "EUR", "eingang", "19 % USt -3,80", "Gutschrift Flyer"),
 ("versicherung", "2027-01-02", "Beispiel Versicherung AG", "BV-2027-5512", "312,00", "EUR", "eingang", "versicherungssteuerpflichtig", "Berufshaftpflicht"),
 ("offen_design", "2027-01-28", "Studio Entwurf GbR", "SE-119", "714,00", "EUR", "eingang", "19 % USt 114,00", "Logo, zahlbar bis 11.02.2027"),
 ("tanken", "2027-01-21", "Tankstelle Platzhalter", "", "64,02", "EUR", "eingang", "19 % USt 10,22", "Super E10"),
 ("RE-2027-001", "2027-01-05", "Weberei Fiktiv GmbH", "RE-2027-001", "2.380,00", "EUR", "ausgang", "19 % USt 380,00", "Beratung Dezember"),
 ("RE-2027-002", "2027-01-18", "Bäckerei Erfunden OHG", "RE-2027-002", "1.190,00", "EUR", "ausgang", "19 % USt 190,00", "Workshop"),
]
# Was beim Abgleich herauskommen muss: (Konto, Datum, Betrag, Name, Zweck, Status, Belege)
U = [
 ("giro", "04.01.2027", "-297,50", "Nordlicht Coworking GmbH", "Rechnung NC-2027-0113", "klar", ["scan_001"]),
 ("giro", "04.01.2027", "-312,00", "Beispiel Versicherung AG", "Beitrag 2027 Vertrag 99812", "klar", ["versicherung"]),
 ("giro", "11.01.2027", "-1.842,00", "Finanzamt Musterstadt", "USt-Voranmeldung 4. Quartal", "fehlt", []),
 ("giro", "12.01.2027", "-970,00", "Lena Beispiel", "Re 2027-03 abzgl. 3 % Skonto", "pruefen", ["texterin"]),
 ("giro", "15.01.2027", "2.380,00", "Weberei Fiktiv GmbH", "RE-2027-001", "klar", ["RE-2027-001"]),
 ("giro", "18.01.2027", "-178,50", "Druckerei Probe GmbH", "Sammelzahlung DP Januar", "pruefen", ["druck_a", "druck_b"]),
 ("giro", "20.01.2027", "-500,00", "Alex Beispiel", "Privatentnahme", "fehlt", []),
 ("giro", "25.01.2027", "23,80", "Druckerei Probe GmbH", "Gutschrift DP-G-017", "klar", ["gutschrift_druck"]),
 ("giro", "26.01.2027", "-39,95", "Telekom Deutschland GmbH", "Mobilfunk Kundennr 123", "fehlt", []),
 ("giro", "27.01.2027", "842,17", "Stripe Payments", "STRIPE PAYOUT", "fehlt", []),
 ("giro", "29.01.2027", "-1.350,00", "Kreditkartenabrechnung", "Ausgleich Karte Januar", "fehlt", []),
 ("giro", "29.01.2027", "-12,90", "", "Entgeltabschluss Kontoführung", "fehlt", []),
 ("karte", "2027-01-06", "-49.00", "CLOUDNEBEL SOFTWARE", "Dublin", "klar", ["invoice-88121"]),
 ("karte", "2027-01-08", "-111.32", "PIXELFORGE INC", "USD 120.00", "pruefen", ["receipt_usd"]),
 ("karte", "2027-01-12", "-95.00", "TRATTORIA BEISPIEL", "Koeln", "pruefen", ["trattoria"]),
 ("karte", "2027-01-14", "-2499.00", "FOTOHAUS MUSTER", "Koeln", "klar", ["kamera"]),
 ("karte", "2027-01-19", "-89.90", "MUSTERBAHN", "Ticket", "klar", ["bahn"]),
 ("karte", "2027-01-21", "-64.02", "PLH STATION 0815", "Koeln", "pruefen", ["tanken"]),
 ("karte", "2027-01-21", "-214.00", "HOTEL MUSTERHOF", "Hamburg", "klar", ["hotel"]),
 ("karte", "2027-01-23", "-27.99", "AMZN Mktp DE", "Bestellung", "fehlt", []),
 ("karte", "2027-01-23", "-27.99", "AMZN Mktp DE", "Bestellung", "fehlt", []),
]
OFFEN = ["offen_design", "RE-2027-002"]


def pdf(b):
    n, d, wer, nr, brutto, w, art, ust, was = b
    c = canvas.Canvas(str(H / "eingang" / f"{n}.pdf"), pagesize=A5, invariant=1)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, 540, "Alex Beispiel Beratung" if art == "ausgang" else wer)
    c.setFont("Helvetica", 10)
    j, m, t = d.split("-")
    z = [("Rechnung an: " + (wer if art == "ausgang" else "Alex Beispiel Beratung, Musterstadt")),
         f"{'Gutschrift' if brutto.startswith('-') else 'Rechnung'} Nr. {nr or '(ohne)'}", f"Datum: {t}.{m}.{j}", "", was, "",
         ust, f"Gesamtbetrag: {brutto} {w}"]
    for i, x in enumerate(z):
        c.drawString(40, 500 - 20 * i, x)
    c.setFillGray(0.55)
    c.drawString(40, 40, "TESTBELEG - alles erfunden, kein echter Beleg")
    c.save()


for o in ("eingang", "bank/giro", "bank/karte"):
    (H / o).mkdir(parents=True, exist_ok=True)
for b in B:
    pdf(b)
giro = [u for u in U if u[0] == "giro"]
kopf = "Auftragskonto;Buchungstag;Valutadatum;Buchungstext;Verwendungszweck;Beguenstigter/Zahlungspflichtiger;Betrag;Waehrung;Info"
z = lambda us: "\r\n".join([kopf] + [f"DE00TEST;{d};{d};UMSATZ;{zw};{n};{x};EUR;Umsatz gebucht" for _, d, x, n, zw, *_ in us]) + "\r\n"
(H / "bank/giro/export_1.csv").write_bytes(z(giro[:8]).encode("cp1252"))
vor = "DE00TEST;31.01.2027;31.01.2027;UMSATZ;noch nicht gebucht;Irgendwer;-5,00;EUR;Umsatz vorgemerkt\r\n"
(H / "bank/giro/export_2.csv").write_bytes((z(giro[5:]) + vor).encode("cp1252"))   # überlappt absichtlich
(H / "bank/karte/karte.csv").write_text("Date,Payee,Description,Amount,Currency\n" + "".join(
    f"{d},{n},{zw},{x},EUR\n" for k, d, x, n, zw, *_ in U if k == "karte"), encoding="utf-8")
(H / "soll.json").write_text(json.dumps({
    "belege": [dict(zip(("datei", "datum", "lieferant", "nummer", "brutto", "waehrung", "art"), (b[0] + ".pdf", *b[1:7]))) for b in B],
    "umsaetze": [dict(zip(("konto", "datum", "betrag", "name", "zweck", "status", "belege"), u)) for u in U],
    "belege_ohne_zahlung": OFFEN}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

# Stripe, PayPal, Shopify Payments

Auf dem Bankkonto kommt nur die Auszahlung an: Verkäufe minus Erstattungen minus Gebühren. Gebucht werden müssen aber die vollen Verkäufe und die Gebühren getrennt. Dafür braucht der Skill den Export des Anbieters. Er kommt als CSV nach `bank/`, das Script erkennt ihn am Aufbau. Überlappende Zeiträume schaden nicht.

## Welcher Export

| Anbieter | Wo | Wichtig |
|---|---|---|
| Stripe | Berichte → Saldo (Balance), Aktivität, **einzelne Zeilen (Itemized)** | Zeitzone Berlin. Spalte Country und `invoice_number` mitnehmen. Der Bericht „Auszahlungsabgleich“ geht auch, dann aber bis zehn Tage nach Monatsende laden, sonst fehlen die letzten Verkäufe |
| PayPal | Berichte → Kontoauszug oder Aktivitäten, CSV | Auf Deutsch stellen. „Zugehöriger Transaktionscode“ und, wenn wählbar, Land mitnehmen |
| Shopify | Einstellungen → Zahlungen → Auszahlungen → Transaktionen → Export | Nur Shopify Payments. Käufe über PayPal stehen im PayPal-Export |

Menüs ändern sich. Zählt, was in der Datei steht. Nach dem ersten Import `abgleich.py monat` und die Tabelle „Zahlungsanbieter“ in `offen.md` mit der Übersicht beim Anbieter vergleichen lassen.

## Fragen, einmal je Anbieter

Kleinunternehmer lassen 1 bis 3 weg, siehe `references/kleinunternehmer.md`.

1. **Steuer auf Verkäufe:** ein Satz für alles → `verkaufssteuer=stripe=19,paypal=19`. Sonst „Gemischte Sätze“ unten.
2. **Kunden im Ausland?** Was verkaufst du? → `verkaufsart=stripe=digital,shopify=ware` (oder `dienstleistung`). Digital heißt automatisch geliefert: Download, Software, Videokurs. Ein Live-Kurs oder Beratung ist eine Dienstleistung.
3. **Private Kunden in der EU?** Bist du für OSS angemeldet oder über der Schwelle? → `oss=ja` (Steuer des Ziellands) oder `oss=nein` (deutsche Steuer). Die Schwelle liegt bei 10.000 € netto im Jahr, für alle EU-Länder zusammen. Weiß er es nicht: Kanzlei fragen, nicht einstellen.
4. **Steuer auf Gebühren:** Steht auf der monatlichen Gebührenrechnung, nicht raten. Kein Steuerausweis und Hinweis auf Steuerschuldnerschaft des Leistungsempfängers: `rc-eu` (Irland) oder `rc-drittland`. Steuerfreie Zahlungsdienste: `0`. Kein Hinweis: Kanzlei fragen. → `gebuehrensteuer=stripe=rc-eu,paypal=0`

`einrichten` ersetzt die ganze Liste, also immer alle Anbieter angeben.

## Was das Script daraus macht

- Jeder Anbieter ist ein eigenes Geldkonto. Vorgabe SKR04: PayPal 1820, Stripe 1830, Shopify 1840, SKR03: 1220, 1230, 1240. Anders bei der Kanzlei: `bankkonten=stripe=1835,…`. Sind schon andere `bankkonten` eingestellt, alle zusammen angeben.
- Je Monat eine Buchung für Verkäufe, Erstattungen und Gebühren, mit Einzelaufstellung ohne Kundennamen. Die Original-CSV aufheben.
- Auszahlungen gehen über Geldtransit und werden mit der Bankbuchung verbunden. Passt der Betrag nicht, zählt der Bankbetrag und der Vorgang kommt auf „prüfen“.
- Gehört ein Verkauf zu einer abgelegten eigenen Rechnung (Name oder Rechnungsnummer), wird er dieser zugeordnet und nicht zusammengefasst. Rechnungen deshalb vor dem Monatsabschluss ablegen.
- Einkäufe mit PayPal brauchen einen Beleg wie jede Zahlung.
- Die Gebührenrechnung des Anbieters ablegen. Stimmt der Betrag, wird sie angehängt und nicht noch einmal gebucht.

## Gemischte Sätze und Land je Verkauf

Genaueste Quelle zuerst:

1. **Bestellexport von Shopify** (Bestellungen → Exportieren, CSV) nach `verkaeufe/`. Liefert Land und Steuer je Bestellung, auch für Käufe über PayPal, wenn dort die Bestell- oder Zahlungsnummer steht.
2. **Eigene Liste** nach `verkaeufe/`, für WooCommerce, Stripe Tax und alles andere: CSV mit `Nummer;Land;Satz;Brutto`. Nummer ist die Nummer beim Zahlungsanbieter, die Rechnungs- oder die Bestellnummer. Zwei Sätze: zwei Zeilen mit Brutto. Claude darf sie aus einem anderen Export umformen, aber keine Werte ergänzen.
3. **Wort in der Beschreibung:** `produktsteuer=E-Book=7,Videokurs=19`
4. `verkaufssteuer` für den Rest

Die Dateien enthalten Kundendaten. Sie bleiben im Ordner und gehen nicht an die Kanzlei, die Aufstellung hat nur Nummer, Betrag und Land.

## Ausland

| Kunde | Ware | Digital | Dienstleistung |
|---|---|---|---|
| EU privat, `oss=nein` | deutsche Steuer | deutsche Steuer | deutsche Steuer, prüfen |
| EU privat, `oss=ja` | Zielland, 4320 / 8320 | Zielland, 4331 / 8331 | deutsche Steuer, prüfen |
| außerhalb der EU | Ausfuhr, 4120 / 8120, Nachweis nötig | 4338 / 8338 | offen, Kanzlei |

- **Firmen in der EU** mit USt-ID gehören nicht in die Sammelbuchung. Dafür die eigene Rechnung ablegen: `--steuer rc-eu` (Leistung) oder `ig-lieferung` (Ware), je mit `--ustid`. Ware an Kunden außerhalb der EU: `--steuer ausfuhr`.
- Hat der Shop einen anderen Satz berechnet, als für das Land zu erwarten ist, bleibt der Verkauf offen. Dann stimmt meist die Steuereinstellung im Shop nicht: dem Menschen sagen.
- Die OSS-Meldung beim Bundeszentralamt macht der Skill nicht. OSS-Schlüssel (240, 280) hat noch keine Kanzlei bestätigt, deshalb immer „prüfen“.
- Sätze und Schwelle: `daten/eu_steuer.json`. Sondergebiete wie Kanaren, Büsingen oder Nordirland kennt der Skill nicht.

## Andere Währungen

- Wird sofort in Euro getauscht (bei Stripe und Shopify üblich, bei PayPal oft), zählt der Eurobetrag. Nichts zu tun.
- Bleibt Guthaben in Dollar stehen, braucht der Skill den Umrechnungskurs des Monats: Tabelle „Umsatzsteuer-Umrechnungskurse“ des Bundesfinanzministeriums, erscheint Anfang des Folgemonats. Nachschlagen, Quelle nennen, eintragen: `kontierung.py kurs 2027-01 USD 1,1673` (1 EUR = 1,1673 USD). Nie einen Tageskurs oder geschätzten Kurs nehmen.
- Späterer Tausch in Euro: gebucht wird nur die Kursdifferenz (4840 / 6880, SKR03 2660 / 2150).
- Bestand in Fremdwährung am Jahresende bewertet die Kanzlei. Bankkonten in Fremdwährung bleiben offen.

## Bleibt offen für die Kanzlei

Dienstleistungen außerhalb der EU, Überschreiten der Schwelle, Teilerstattung bei zwei Steuersätzen, Auslandsverkäufe von Kleinunternehmern, Gutscheine, Trinkgelder, Einbehalte, Kredite, Marktplätze, Lager im Ausland. Fehlt das Land im Export (Shopify ohne Bestellexport), sagt der Skill das dazu. Bei Stripe ist es oft nur das Land der Karte.

Lesefunktionen sind nach den Beschreibungen der Anbieter gebaut und mit erfundenen Daten getestet. Unbekannte Zeilen landen auf der Liste, nie in einer Summe.

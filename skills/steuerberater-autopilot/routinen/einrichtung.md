# Einrichtung

Einmal gemeinsam. Am Ende stehen Ordner, Einstellungen, eine geplante Aufgabe und ein Probelauf.

## 1. In einer Nachricht fragen

- Wo soll der Buchhaltungsordner liegen? (Vorschlag: `~/Buchhaltung`)
- Nutzt du Lexware Office oder sevDesk? Wenn ja: Buchhaltungs-Autopilot empfehlen und stoppen.
- Für welche Firma genau (Name wie auf Rechnungen)? Gibt es weitere Firmen? Je Firma ein eigener Ordner.
- In welche Postfächer und Adressen gehen die Rechnungen dieser Firma?
- Welche Konten und Karten sind geschäftlich?
- Aus welchen Portalen holst du Rechnungen? (getestet wird mit Amazon, Google Ads, Meta, LinkedIn, Adobe, Telekom; andere als Versuch)
- Darf ich bei Restaurantbelegen im Kalender nach Anlass und Teilnehmern schauen?
- Bist du Kleinunternehmer (§ 19 UStG, keine Umsatzsteuer auf deinen Rechnungen)? Wenn ja: `references/kleinunternehmer.md`
- Mail-Adresse der Kanzlei?

## 2. Speichern

```bash
python3 scripts/belege.py einrichten ~/Buchhaltung firma="Muster Beratung" portale=amazon,meta kalender=ja kleinunternehmer=nein steuerberater_mail=kanzlei@example.de eigene_konten="Kreditkartenabrechnung,Tagesgeld"
```

`auslagen_an`: Namen, denen die Firma Auslagen erstattet, meist der Inhaber selbst.
`eigene_konten`: Wörter, an denen Umbuchungen zwischen eigenen Konten zu erkennen sind.

### Für Buchungsvorschläge (kann später kommen)

- Einzelunternehmen/Freiberufler oder GmbH/UG? → `rechtsform=einzel` oder `kapital`
- EÜR oder Bilanz? → `buchungsweise=zahlung` oder `rechnung`. GmbH und UG bilanzieren immer.
- Ab welchem Monat? → `startmonat=2027-01`. Was davor liegt, wird nicht gebucht.
- Von der Kanzlei: Kontenrahmen (`skr=03` oder `04`), `beraternummer`, `mandantennummer`, `sachkontenlaenge` (meist 4), `wj_beginn` (MM-TT). Fehlende Nummern werden zu Platzhaltern, das steht dann in der Notiz.
- Bucht die Kanzlei die Bank selbst (Kontoumsätze in DATEV)? Dann `zahlungen_exportieren=nein`, sonst steht alles doppelt.
- Verkaufst du über Stripe, PayPal oder Shopify? → `references/zahlungsanbieter.md`
- Schreibst du Rechnungen mit Zahlungsziel? → `zahlungsziel_tage=14` (gilt, wenn auf der Rechnung kein Datum steht)
- Mehrere Konten: `bankkonten=giro=1800,karte=1810` (Unterordner in `bank/` = Sachkonto, Nummern von der Kanzlei).

## 3. Zugänge prüfen

- **Mail:** Ist ein Postfach verbunden, einmal nach Rechnungen der letzten 7 Tage suchen. Sonst den passenden Connector vorschlagen. Es geht auch ohne: Rechnungen dann in `eingang/` speichern.
- **Bank:** Der Mensch exportiert im Online-Banking die Umsätze als CSV nach `bank/` (bei mehreren Konten je ein Unterordner). Claude meldet sich nicht bei der Bank an. Mit `abgleich.py umsaetze` prüfen, ob Datum, Betrag und Name stimmen, und drei Zeilen zeigen.
- **Portale:** Der Mensch meldet sich selbst im Browser an. Claude öffnet jedes Portal einmal und sucht die Rechnungsseite.

## 4. Geplante Aufgabe

Täglich, z. B. 3:10 Uhr, oder zu einer Zeit, zu der der Rechner an ist:

```
Steuerberater-Autopilot: Nachtschicht.
Nutze den Skill steuerberater-autopilot, Anleitung routinen/nacht.md. Buchhaltungsordner: PFAD.
Du läufst ohne mich: keine Rückfragen, Unklares auf die Liste. Schick am Ende die Morgen-Nachricht.
```

Dazu einmal sagen: Der Rechner muss laufen, denn Ordner und Portale liegen dort. Und der Bank-Export bleibt Handarbeit, einmal im Monat reicht.

## 5. Probelauf

Nachtschicht mit den letzten 7 Tagen, beaufsichtigt. Vor dem ersten Ablegen die gefundenen Rechnungen als Liste zeigen und bestätigen lassen.

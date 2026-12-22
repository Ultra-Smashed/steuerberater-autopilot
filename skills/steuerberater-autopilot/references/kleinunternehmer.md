# Kleinunternehmer (§ 19 UStG)

Nicht verwechseln mit Kleingewerbe. Es geht nur darum, ob jemand Umsatzsteuer berechnet.

## Einrichten

`kleinunternehmer=ja`, dazu fragen:

- Hast du in diesem Jahr erst angefangen? → `gruendungsjahr=2027`
- Wie hoch waren deine Einnahmen im Jahr vor dem Startmonat? → `vorjahresumsatz=18.500`
- Beginnt der Skill mitten im Jahr: Einnahmen seit Januar? → `umsatz_vor_start=9.000`

## Was das Script macht

- **Ausgaben:** voller Betrag, keine Vorsteuer. Reverse Charge mit Schlüssel 95 (ohne Vorsteuer). Diese Steuer muss auch ein Kleinunternehmer anmelden und zahlen, das unbedingt einmal sagen.
- **Einnahmen:** eigene Rechnungen mit `--steuer 0`. Konto 4184 (SKR04) oder 8192 (SKR03), gültig seit 2026. Verkäufe über Stripe, PayPal und Shopify brauchen keine `verkaufssteuer`.
- **Umsatzsteuer auf der eigenen Rechnung:** bleibt offen. Wer sie ausweist, schuldet sie, bis die Rechnung berichtigt ist. Nicht als Tippfehler abtun und nicht auf `0` setzen, wenn auf dem Beleg etwas anderes steht.
- **Kunden im Ausland:** bleiben offen.

## Grenzen

`kontierung.py umsatzgrenze`. Gezählt wird, was eingegangen ist, nicht was berechnet wurde.

| Grenze | Folge |
|---|---|
| über 25.000 € im Vorjahr | ab 1. Januar Umsatzsteuer |
| über 100.000 € im laufenden Jahr | sofort, schon für die Einnahme, die darüber führt |
| über 25.000 € im Gründungsjahr | sofort, ebenso |

Einnahmen über der Grenze bleiben offen. Der Wechsel ist Sache der Kanzlei, danach `kleinunternehmer=nein`. Die Zahl ist eine Näherung: Anlagenverkäufe, Auslandsumsätze und bestimmte steuerfreie Umsätze zählen anders, Bareinnahmen und Zahlungen ohne Rechnung fehlen. Bei Hinweisen zur Grenze immer zur Kanzlei schicken.

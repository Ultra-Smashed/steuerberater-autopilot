# Abgleich und Fehlliste

1. `abgleich.py monat JJJJ-MM` ausführen. Bei Warnungen zuerst die klären, meist fehlt ein Bank-Export.
2. Die wichtigsten Zahlen nennen: Bewegungen, klar, prüfen, ohne Beleg. Dann `offen.md` gemeinsam durchgehen, größte Beträge zuerst, höchstens fünf Fragen auf einmal.
3. Antworten eintragen:

| Der Mensch sagt | Befehl |
|---|---|
| „privat“ | `abgleich.py entscheiden U-… privat` |
| „nur umgebucht“ | `abgleich.py entscheiden U-… umbuchung` |
| „dafür gibt es keinen Beleg“ | `abgleich.py entscheiden U-… kein-beleg "Grund"` |
| „die Zuordnung stimmt“ oder „gehört zu Beleg X“ | `abgleich.py entscheiden U-… beleg B-…` (mehrere IDs möglich) |
| „doch nicht“ | `abgleich.py entscheiden U-… zuruecknehmen` |

4. Danach neu abgleichen und das Ergebnis in einem Satz nennen.

## Was „klar“ und „prüfen“ heißt

- **klar:** Betrag stimmt auf den Cent, dazu Rechnungsnummer im Verwendungszweck oder Name und Datum passend.
- **prüfen:** Es passt wahrscheinlich, aber etwas weicht ab: Skonto, Trinkgeld, Fremdwährung, eine Zahlung für mehrere Rechnungen, anderer Name oder großer Abstand. Nie von selbst bestätigen.
- **fehlt:** kein passender Beleg. Bei Sammelauszahlungen (Stripe, PayPal, Shopify) fehlt der Export des Anbieters, nicht eine einzelne Rechnung: `references/zahlungsanbieter.md`.
- **sammel:** Verkäufe, Erstattungen und Gebühren aus so einem Export. Sie werden je Monat zusammen gebucht.

## Auslagen

Hat der Mensch etwas privat bezahlt und sich das Geld vom Firmenkonto überwiesen, ist die Überweisung **nicht** der Beleg. Gebraucht wird der Kassenbon des Kaufs. Den Laden als `--lieferant` ablegen, dann findet der Abgleich ihn über den Verwendungszweck („Thalia“). Bei Café oder Restaurant zusätzlich Anlass und Teilnehmer, siehe `references/bewirtung.md`. Eine Zahlung an sich selbst ohne Zweck nie als Auslage annehmen, sondern fragen.

## Rechnungen im Entwurf

Kommt Geld zu einer eigenen Rechnung, die noch ein Entwurf ist, muss der Mensch sie erst fertigstellen. Entwürfe nicht ablegen, auf die Liste.

„kein-beleg“ heißt nur, dass keiner kommt. Was das steuerlich bedeutet, klärt die Kanzlei.

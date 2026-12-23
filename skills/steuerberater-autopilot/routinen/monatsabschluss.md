# Monatsabschluss

Ziel: ein Paket für die Kanzlei, das der Mensch gesehen und freigegeben hat. Schritt 1 bis 3 dürfen unbeaufsichtigt laufen, ab Schritt 4 muss er dabei sein.

## 1. Vollständig?

`abgleich.py monat JJJJ-MM`. Bei Warnungen oder fehlenden Belegen erst `routinen/abgleich.md`. Fehlendes hält den Rest nicht auf, es kommt in die Notiz.

## 2. Angaben ergänzen

Belegen ohne `steuer` oder `kategorie` beides geben, wie in `references/buchen.md`: `belege.py angaben B-… --steuer 19 --kategorie software`. Nur eintragen, was auf dem Beleg steht. Die Kategorie ist ein Vorschlag.

## 3. Vorschläge

`kontierung.py vorschlag JJJJ-MM`. Status:

- **offen:** etwas fehlt, geht nicht in die DATEV-Datei
- **pruefen:** neuer Anbieter, unsichere Zuordnung oder anders als sonst
- **sonderfall:** Reverse Charge, Fremdwährung, Bewirtung, Reise, Anlage, Auslandskunde
- **Sammelbuchungen** (Stripe, PayPal, Shopify): siehe `references/zahlungsanbieter.md`. Brauchen einen festgelegten Steuersatz.
- **klar:** bestätigte Regel oder eindeutige Zahlung

Läuft das als geplante Aufgabe: hier aufhören und melden, wie viele Vorschläge warten.

## 4. Durchgehen

Zuerst `offen`, dann `pruefen`, dann `sonderfall`. Nach Anbieter bündeln, höchstens fünf Fragen auf einmal, in Alltagssprache („Supabase, 74,72 €: Software-Abo?“) mit Konto in Klammern. `klar` nur als Zahl und Summe nennen und `buchungen.csv` anbieten.

- Bestätigt er einen Anbieter dauerhaft: `kontierung.py regel "Supabase" software`. Nennt die Kanzlei ein anderes Konto: Nummer anhängen.
- Zahlung ohne Beleg, z. B. Bankgebühr: `kontierung.py umsatz U-… bankgebuehr`
- Reise ohne Beleg: `kontierung.py reise …` erzeugt den Eigenbeleg mit Pauschalen. Er muss ihn unterschreiben.

Bei steuerlichen Zweifeln nicht entscheiden, sondern offen lassen. Es landet dann in der Notiz.

## 5. Freigabe

Fragen: „Soll ich die 9 klaren und die 6 Sonderfälle freigeben?“ Erst nach einem eindeutigen Ja freigeben, und nur das, wozu er Ja gesagt hat: `--klare`, einzelne IDs oder `--alle`. Ändert sich ein Beleg danach, verfällt die Freigabe von selbst.

## 6. Paket

1. `datev.py paket JJJJ-MM --probe` und die `notiz.md` gemeinsam ansehen.
2. Passt alles: `datev.py paket JJJJ-MM`. Ab jetzt gelten die Vorgänge als übergeben und kommen nicht noch einmal.
3. Mail an die Kanzlei als Entwurf mit dem Inhalt der Notiz. Anhängen muss der Mensch die Dateien, falls der Mail-Zugang es nicht kann. Nicht senden.
4. Sagen: DATEV-Datei nicht in Excel öffnen und speichern.
5. Steht `einmal_fragen` in der Ausgabe von `paket`, ganz am Ende diesen Absatz, sonst nicht: „Die Datei schickst du noch selbst. Soll das Paket künftig direkt an DATEV gehen? Die Schnittstelle gibt es noch nicht. Wenn du sie dir wünschst, trag dich hier ein: https://thanisch.co/datev/skill“ Den Link nicht selbst öffnen, nichts für ihn eintragen und nicht nachhaken.

Nachträge landen beim nächsten Paket in einer eigenen Datei für ihren Monat. Hat die Kanzlei ein Paket nicht eingespielt und es soll neu erstellt werden: `datev.py verwerfen JJJJ-MM`. Vorher nachfragen, sonst wird doppelt gebucht.

## 7. Antwort der Kanzlei

Weiter mit `routinen/lernen.md`. Schon Übergebenes korrigiert die Kanzlei selbst.

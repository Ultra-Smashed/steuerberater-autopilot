# Aus Korrekturen lernen

Regeln entstehen nie von selbst. Das Script schlägt vor, der Mensch bestätigt, dann `kontierung.py regel`.

**Die Kanzlei schreibt eine Mail:** Korrektur in eine Regel übersetzen, zeigen, nach dem Ja speichern: `kontierung.py regel "Supabase" software 6835`. Eigene Nummern für Kunden und Lieferanten: `kontierung.py personenkonto "Name" 70015`. Bankkonten und Zahlungsanbieter: Einstellung `bankkonten`.

**Die Kanzlei schickt ihren Buchungsstapel** (DATEV-Format, Buchungsstapel als CSV, nicht über Excel gespeichert): `kontierung.py lernen DATEI.csv`. Das vergleicht mit dem, was wir übergeben haben, und zeigt:

- fertige Befehle für Anbieter, die einheitlich anders gebucht wurden
- andere Steuerschlüssel: nicht als Regel speichern, sondern verstehen. Meist war `--steuer` am Beleg falsch, dann künftig richtig erfassen
- nicht gefundene Buchungen: aufgeteilt, gelöscht oder noch nicht gebucht. Nachfragen, nichts daraus schließen

**Aus eigenen Freigaben:** `kontierung.py lernen` ohne Datei nennt Anbieter, die schon zweimal gleich freigegeben wurden. Gut am Ende eines Monatsabschlusses.

Alle Vorschläge zusammen in einer Nachricht zeigen, in Alltagssprache mit Konto in Klammern. Übergebene Monate nicht neu exportieren, die Korrektur steht schon bei der Kanzlei.

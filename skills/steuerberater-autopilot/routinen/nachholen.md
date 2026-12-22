# Ein ganzes Jahr nachholen

Für „Hol alle Belege für 2026“ oder wenn mehrere Monate liegen geblieben sind. Dauert länger und läuft deshalb in Etappen. Nach jeder Etappe kurz den Stand melden, damit man jederzeit unterbrechen und später weitermachen kann.

1. **Einrichtung vorhanden?** Sonst zuerst `routinen/einrichtung.md`. `startmonat` ist der erste Monat, der gebucht werden soll, z. B. `2026-01`. Vorher klären, was die Kanzlei schon hat: Bereits gebuchte Monate nicht noch einmal übergeben, sonst steht alles doppelt.
2. **Bank zuerst.** CSV-Export für das ganze Jahr von jedem Konto, dazu Stripe, PayPal und Shopify. Mit `abgleich.py monat` je Monat steht dann fest, was überhaupt gesucht wird.
3. **Postfach, Monat für Monat,** mit festen Grenzen statt `newer_than`, sonst wie in `routinen/nacht.md`:
   ```
   after:2026/01/01 before:2026/02/01 -in:sent (Rechnung OR Invoice OR Receipt OR Quittung OR Beleg OR Gutschrift)
   ```
   Alle Trefferseiten lesen. Eigene gesendete Rechnungen ebenso (`in:sent`).
4. **Portale:** je Portal einmal alle Rechnungen des Jahres laden, `references/portale.md`.
5. **Eingang:** Papierbelege und Fotos nach `eingang/`, dann ablegen.
6. **Abgleich je Monat,** danach gezielt nach Lücken suchen: erst wiederkehrende Anbieter (fehlt eine Rechnung im März, fehlt sie oft auch im April), dann große Beträge.
7. **Fehlliste** für das ganze Jahr nach Anbieter bündeln, höchstens fünf Fragen auf einmal.
8. **Vorschläge und Freigabe** Monat für Monat, ältester zuerst, nach `routinen/monatsabschluss.md`. Regeln aus dem Januar gelten für alle weiteren Monate, der Aufwand sinkt schnell.

Das Ergebnis sind Belege, Buchungsvorschläge und je Monat eine DATEV-Datei. Den Jahresabschluss selbst (Abschreibungen, Abgrenzungen, Bewertung, Steuererklärungen) macht die Kanzlei. Das klar sagen, wenn jemand „den Jahresabschluss“ verlangt.

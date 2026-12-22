# Offene Rechnungen und Mahnungen

Verschickt wird nichts. Es entstehen Entwürfe, senden muss der Mensch.

1. `mahnung.py offen`. Bei `warnung` stoppen: Ohne aktuellen Bank-Export mahnt man womöglich jemanden, der bezahlt hat. Zahlt er auch über PayPal oder Stripe, müssen deren Exporte ebenfalls aktuell sein.
2. Zuerst `vorher_klaeren` besprechen (Teilzahlung, Gutschrift, unsichere Zuordnung). Solange etwas offen ist, keine Mahnung.
3. Die Liste zeigen: Kunde, Betrag, Tage überfällig, letzte Stufe, nächster Schritt. `faellig_angenommen` heißt: Das Datum ist geschätzt. Auf der Rechnung nachsehen und mit `belege.py angaben B-… --faellig JJJJ-MM-TT` eintragen, bevor jemand gemahnt wird.
4. Er sagt, wer eine Mail bekommt. Absprache oder Streit: `mahnung.py ruhen B-… "Ratenzahlung bis März"`.
5. Entwurf im Postfach anlegen, möglichst als Antwort auf die Rechnungsmail. Mail-Adresse aus der bisherigen Korrespondenz, nie raten.
6. Erst wenn er sagt, dass sie raus ist: `mahnung.py gesendet B-… 1`.

## Ton

| Stufe | Inhalt |
|---|---|
| 1 Zahlungserinnerung | freundlich, geht von einem Versehen aus. Nummer, Datum, Betrag, neue Frist als Datum. Keine Kosten |
| 2 Mahnung | sachlich, nennt die Erinnerung, neue Frist (7 bis 10 Tage) |
| 3 letzte Mahnung | kurz und klar, letzte Frist, kündigt an, dass er danach weitere Schritte prüft. Nichts androhen, was er nicht vorhat |

Immer: „Hat sich das überschnitten, ist diese Mail hinfällig.“ Rechnung noch einmal anhängen.

## Zinsen und Pauschale

Nur wenn er es will, frühestens ab Stufe 2: `mahnung.py zinsen B-… --ab JJJJ-MM-TT --kunde firma`. `--ab` ist der erste Tag im Verzug, nicht einfach der Tag nach der Fälligkeit. Verzug beginnt meist mit einer Mahnung, mit einem vertraglich vereinbarten festen Datum oder 30 Tage nach Fälligkeit und Zugang der Rechnung, bei Privatkunden nur mit Hinweis darauf in der Rechnung. Ist unklar, ab wann: ohne Zinsen mahnen. Die 40-€-Pauschale gibt es nur gegenüber Unternehmen.

Nach Stufe 3 entscheidet er selbst über Inkasso, Mahnbescheid oder Anwalt. Bei Streit über die Rechnung oder naher Verjährung an einen Anwalt verweisen. Das hier ist keine Rechtsberatung.

# Nachtschicht

Ziel: Jede neue Rechnung liegt richtig benannt im Monatsordner. Zuerst `belege.py einstellungen` lesen. Fehlt der Ordner, abbrechen und das melden.

## 1. Postfach

Zeitraum: `mail_tage`, nach ausgefallenen Läufen entsprechend länger. Gmail:

```
newer_than:3d -in:sent (Rechnung OR Invoice OR Receipt OR Quittung OR Beleg OR Gutschrift)
```

Einmal so suchen (findet auch Rechnungen, die nur als Link kommen). Danach für jede Zahlung ohne Beleg gezielt nach dem Anbieter suchen, denn manche schreiben keins dieser Wörter in die Mail. Findet sich zu vielen Anbietern nichts, laufen die Rechnungen vermutlich in ein anderes Postfach: nachfragen. Sind mehrere Postfächer eingerichtet, alle durchsuchen; dieselbe Rechnung in zwei Postfächern erkennt `ablegen` als `schon_da`. Alle Trefferseiten lesen, nicht nur die erste. Dann `belege.py neu mail:ID …`, um Erledigtes auszusortieren.

Je Mail entscheiden:

- **Rechnung an mich:** Anhang nach `eingang/` speichern, weiter mit Schritt 4 (`--quelle mail:ID`).
- **Meine Rechnung an einen Kunden** (Kopie, gesendet): ebenso, mit `--art ausgang` und `--faellig`, wenn ein Zahlungsziel draufsteht. Gesendete Rechnungen zusätzlich suchen: `in:sent newer_than:3d has:attachment (Rechnung OR Invoice)`.
- **Rechnung steht direkt in der Mail** (z. B. ManyChat): Mail als HTML-Datei speichern und ablegen.
- **Bestellbestätigung:** ist keine Rechnung, auch wenn der Betrag stimmt. Nicht ablegen, Rechnung im Kundenkonto auf die Liste.
- **Nur ein Link:** gehört er zu einem Portal aus den Einstellungen, in Schritt 2. Sonst auf die Liste, fremde Links nicht öffnen.
- **Keine Rechnung** (Angebot, Mahnung, Newsletter, Versandmeldung): überspringen.
- **Unklar:** auf die Liste.

Kann der Mail-Zugang keine Anhänge speichern, die Mail auf die Liste setzen und **nicht** als erledigt merken.

## 2. Portale

Nur die aus `portale`, Wege in `references/portale.md`. Download nach `eingang/`, `--quelle portal:NAME:NUMMER`. Klappt es nicht, Portal auf die Liste.

## 3. Eingangsordner

`belege.py eingang` zeigt alles, was noch nicht abgelegt ist, auch Fotos und Scans des Menschen.

## 4. Ablegen

Jede Datei ansehen (PDF lesen, Foto anschauen, XML mit `belege.py lesen`) und ablegen:

```bash
python3 scripts/belege.py ablegen DATEI --datum 2027-01-12 --lieferant "Muster GmbH" --brutto "119,00" --nummer RE-123 --waehrung EUR --steuer 19 --quelle mail:ID
```

- **Richtige Firma?** Der Rechnungsempfänger muss zu `firma` passen. Viele haben mehrere Firmen und Privates in einem Postfach. Rechnung an jemand anderen: nicht ablegen, Quelle merken. Kein Empfänger drauf (Kassenbon): ablegen, wenn eine Zahlung vom Firmenkonto dazu passt, sonst auf die Liste.
- Zugangsdaten oder Passwörter auf Rechnungen nie wiederholen.
- `datum` ist das Rechnungsdatum, `brutto` der Endbetrag. Teilzahlungen und „noch zu zahlen“ sind nicht der Endbetrag.
- `steuer` genau so, wie sie auf dem Beleg steht, siehe `references/buchen.md`. Unklar: weglassen, dann fragt der Monatsabschluss nach.
- Gutschriften mit Minus. Bei eigenen Rechnungen `--art ausgang`, `--lieferant` ist dann der Kunde.
- Mehrere Rechnungen in einer PDF: nicht ablegen, auf die Liste.
- XML und PDF derselben Rechnung: die XML ablegen und die PDF im Eingang lassen. Bei ZUGFeRD steckt die XML in der PDF, dann die PDF ablegen.
- Betrag, Datum oder Anbieter nicht sicher lesbar: nicht ablegen, auf die Liste.
- `vielleicht_doppelt`: beide ansehen. Wirklich zwei Rechnungen: mit `--trotzdem`. Dieselbe: lassen. Unsicher: Liste.

**Erst nach** `abgelegt` oder `schon_da` die Quelle merken: `belege.py merken mail:ID`. Bei mehreren Anhängen erst, wenn alle erledigt sind. Auch sicher aussortierte Mails merken. Eine Datei, die bewusst im Eingang bleibt (Doppelte, PDF zur XML), mit `belege.py merken "datei:DATEINAME"` merken, sonst taucht sie jede Nacht wieder auf.

Restaurantbelege: `references/bewirtung.md`.

## 5. Abgleich

Für den laufenden und den vorigen Monat `abgleich.py monat JJJJ-MM`, falls Exporte da sind. Zu neuen Einträgen unter „fehlt“ einmal gezielt suchen: Postfach nach Name und Betrag (`119,00` und `119.00`), dann das Portal. Gefundenes ablegen, danach neu abgleichen. Gesuchtes merken (`merken jagd:UMSATZ-ID`), damit nicht jede Nacht dieselbe Suche läuft.

Danach `mahnung.py offen`. Nur melden, wenn ein `naechster_schritt` dasteht („Saumselig GmbH, 200 € seit 27 Tagen fällig: Erinnerung?“). Nachts keine Mahnung entwerfen. Bei Kleinunternehmern zusätzlich `kontierung.py umsatzgrenze` und die Hinweise zur Grenze melden, sobald sie neu sind (braucht `startmonat`).

## 6. Morgen-Nachricht

```
Belege sortiert · 7 neu · 3 fehlen im Januar

Für dich:
- Telekom, 39,95 € am 26.01.: Rechnung fehlt
- Trattoria, 86,40 €: Wer war dabei, und was war der Anlass?

Nicht gelaufen: Amazon (abgemeldet)
```

Die erste Zeile muss allein verständlich sein. Höchstens 10 Punkte, der Rest steht in `offen.md`. Warnungen aus dem Abgleich immer nennen: Ohne vollständigen Bank-Export heißt „nichts fehlt“ nichts. Gab es nichts Neues, auch das melden. Dieselbe Nachricht nach `protokoll/JJJJ-MM-TT.md` schreiben.

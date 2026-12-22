# Steuer und Kategorie erfassen

## `--steuer`: was auf dem Beleg steht

| Auf dem Beleg | Angabe |
|---|---|
| nur 19 % oder nur 7 % | `19` bzw. `7` |
| beides (Restaurant, Hotel) | `19:36,40+7:50,00`, Bruttobeträge je Satz |
| keine Steuer, deutscher Anbieter (Kleinunternehmer, Versicherung, Behörde) | `0` |
| keine deutsche Steuer, Firma in einem anderen EU-Land | `rc-eu` |
| keine deutsche Steuer, Firma außerhalb der EU (USA, UK, Schweiz, Singapur) | `rc-drittland` |
| eigene Rechnung an Firma im EU-Ausland ohne Steuer | `rc-eu` und `--ustid` des Kunden |
| eigene Rechnung an Firma außerhalb der EU ohne Steuer | `rc-drittland` |
| eigene Rechnung über **Ware** an EU-Firma ohne Steuer | `ig-lieferung` und `--ustid` |
| eigene Rechnung über **Ware** in ein Land außerhalb der EU | `ausfuhr` |

Es zählt die Adresse des Rechnungsstellers, nicht die Marke: Google Workspace kommt aus Irland (`rc-eu`), AWS rechnet über eine deutsche Niederlassung mit 19 % ab (`19`).

**Nicht erfassen, sondern offen lassen und in die Notiz:**

- Anbieter im Ausland berechnet trotzdem Steuer. Ob sie abziehbar ist oder § 13b gilt, klärt die Kanzlei.
- Waren (nicht Leistungen) aus dem Ausland. Das ist ein innergemeinschaftlicher Erwerb oder eine Einfuhr, das kann der Skill nicht.
- Bauleistungen, Anzahlungen, Schlussrechnungen, Privatanteile, ausländische Umsatzsteuer.

Eigene Rechnungen von Kleinunternehmern: `0`, siehe `references/kleinunternehmer.md`.

## `--kategorie`

`kontierung.py kategorien` zeigt alle. Häufige Fallen:

- **Software oder Anschaffung?** Abo und Nutzung auf Zeit: `software`. Gekauftes Gerät: `anschaffung`.
- **Bewirtung oder Aufmerksamkeit?** Essen mit Geschäftspartnern: `bewirtung`, mit Notiz „Anlass: … · Teilnehmer: …“. Kaffee und Kekse im Büro: `aufmerksamkeit`. Essen nur mit eigenen Leuten: offen lassen.
- **Hotel mit Frühstück:** nach Steuersätzen aufteilen, `reise-hotel`.
- **Jahresabo über den Jahreswechsel:** `software`, bei Bilanz in der Notiz erwähnen (Abgrenzung macht die Kanzlei).

## Was das Script daraus macht

- Bewirtung: 70 % abziehbar, 30 % nicht, je Steuersatz.
- Fremdwährung: gebucht wird der Eurobetrag vom Konto. Ohne Zahlung bleibt der Beleg offen.
- Anschaffung bis 800 € netto: Sofortabzug als Vorschlag. Darüber: Anlage, die Kanzlei entscheidet über Konto und Abschreibung.
- Skonto wird bei Bilanz nicht ausgebucht, der Rest bleibt für die Kanzlei stehen.

Werte und Quellen: `daten/steuerwerte.json`, `daten/kategorien.json`. Beide jährlich prüfen.

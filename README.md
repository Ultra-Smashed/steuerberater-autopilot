# Steuerberater-Autopilot

Ein Skill für Claude. Er macht die Vorbuchhaltung für deinen Steuerberater, **ohne Lexware, sevDesk oder ein anderes Buchhaltungsprogramm**. Er sammelt deine Belege, findet jede Zahlung ohne Beleg, schlägt die Buchungen vor und erzeugt nach deiner Freigabe eine DATEV-Datei für die Kanzlei.

Kostenlos, MIT-Lizenz. Du nutzt schon Lexware Office oder sevDesk? Dann nimm den [Buchhaltungs-Autopilot](https://github.com/Ultra-Smashed/buchhaltungs-autopilot).

> **Beta (0.4.2).** Teste zuerst mit einem Monat und gib die Datei deiner Kanzlei mit der Bitte, sie vor der Übernahme zu prüfen. [Was noch nicht geprüft ist](#beta-was-noch-nicht-geprüft-ist)

Die Morgen-Nachricht sieht so aus (Beispiel):

```
Belege sortiert · 7 neu · 3 fehlen im Januar

Für dich:
- Telekom, 39,95 € am 26.01.: Rechnung fehlt
- Trattoria, 86,40 €: Wer war dabei, und was war der Anlass?

Nicht gelaufen: Amazon (abgemeldet)
```

## Was er macht

| | |
| --- | --- |
| **Sammeln** | Rechnungen aus Postfach, Eingangsordner und Portalen holen, benennen, nach Monat sortieren. Liest auch E-Rechnungen als XML und erkennt Doppelte |
| **Abgleichen** | Belege mit dem CSV-Export deiner Bank vergleichen und jede Zahlung ohne Beleg melden, mit Hinweis, wo er liegen könnte |
| **Vorschlagen** | Konten nach SKR03 oder SKR04, für EÜR oder Bilanz. Auch Reverse Charge, Bewirtung, Reisekosten, Anschaffungen, Auslagen und Kleinunternehmer |
| **Shops** | Auszahlungen von Stripe, PayPal und Shopify in Verkäufe, Erstattungen und Gebühren aufteilen, auch mit 7 % und 19 %, EU-Kunden (OSS), Drittland und Fremdwährung |
| **Mahnen** | überfällige eigene Rechnungen finden, Erinnerung und Mahnung als Entwurf |
| **Übergeben** | nach deiner Freigabe: DATEV-Buchungsstapel, Belege und eine Notiz mit allem, was offen ist |
| | Direkt an DATEV übertragen kann er noch nicht. Wünschst du dir das? [Trag dich ein](https://thanisch.co/datev/github) |
| **Lernen** | aus Korrekturen der Kanzlei Regeln vorschlagen, die ab dem nächsten Monat gelten |

## Was er nie macht

- Etwas freigeben. Ohne dein Ja entsteht keine DATEV-Datei
- Mails verschicken, nur Entwürfe
- Im Browser Passwörter eingeben, etwas kaufen oder ändern
- Raten. Unklares kommt auf die Liste und in die Notiz an die Kanzlei
- Voranmeldungen oder OSS-Meldungen abgeben

Er ersetzt keinen Steuerberater, sondern nimmt ihm und dir das Zusammensuchen ab.

## Was du brauchst

- Claude mit Skills, für die Nachtschicht zusätzlich geplante Aufgaben
- einen Ordner auf deinem Rechner, zum Beispiel `~/Buchhaltung`, mit Claude verbunden
- den Umsatz-Export deiner Bank als CSV, einmal im Monat
- optional ein verbundenes Postfach (getestet mit Gmail) und einen Browser, den Claude bedienen kann

Nachts muss dein Rechner laufen, denn Ordner und Portale liegen dort. Die Scripts brauchen Python 3.10 oder neuer und keine Zusatzpakete.

## Installation

### Claude-App

Den Link in einen neuen Chat einfügen:

```
https://github.com/Ultra-Smashed/steuerberater-autopilot

Installier diesen Skill für mich.
```

Oder von Hand:

1. [`steuerberater-autopilot.zip`](https://github.com/Ultra-Smashed/steuerberater-autopilot/raw/main/steuerberater-autopilot.zip) herunterladen (nicht entpacken).
2. In Claude unter **Settings → Capabilities** **Code execution and file creation** einschalten (neuere Ansicht: **Create and edit files**).
3. **Customize → Skills** → **+** → **Create skill → Upload a skill** und die ZIP-Datei wählen.

Die Menünamen können in der deutschen Oberfläche übersetzt sein.

### Claude Code

```
/plugin marketplace add Ultra-Smashed/steuerberater-autopilot
/plugin install steuerberater-autopilot@steuerberater-autopilot
```

## Einrichten

Schreib Claude: **„Richte den Steuerberater-Autopiloten ein.“** Claude fragt nach Firma, Postfächern, Konten und Portalen, legt den Ordner an und macht einen Probelauf.

Ein ganzes Jahr aufarbeiten: **„Hol alle Belege für 2026.“** Den Jahresabschluss selbst macht weiter die Kanzlei.

Frag deine Kanzlei am besten vorher nach Kontenrahmen (SKR03 oder SKR04), Beraternummer, Mandantennummer und Sachkontenlänge, und ob sie die Bank selbst einspielt. Fehlende Nummern ersetzt der Skill durch Platzhalter.

Ausführliche Anleitung: [thanisch.co/wissen/guides/steuerberater-autopilot](https://thanisch.co/wissen/guides/steuerberater-autopilot)

## Beta: was noch nicht geprüft ist

- **Keine Kanzlei hat bisher eine Datei eingespielt.** Das Format besteht die eigene Prüfung und die eines unabhängigen Open-Source-Programms, nicht das offizielle DATEV-Prüfprogramm.
- **Stripe, PayPal und Shopify** sind nur mit erfundenen Daten getestet. Vergleiche die Summen beim ersten Mal mit der Übersicht des Anbieters.
- **Steuerschlüssel für OSS** (240 und 280) stammen nicht aus DATEV-Unterlagen. Diese Buchungen stehen immer auf „prüfen“.
- **Nachtschicht:** bisher nur beaufsichtigt gelaufen.
- **Portale:** getestet ist nur OpenAI. Die Wege zu den anderen sind beschrieben, aber nicht ausprobiert.

Offen für die Kanzlei bleiben unter anderem Wareneinkauf im Ausland, Bankkonten in Fremdwährung, Dienstleistungen außerhalb der EU und Auslandsverkäufe von Kleinunternehmern. Kasse und Lohn kann er nicht.

**Etwas stimmt nicht?** Leg ein [Issue](https://github.com/Ultra-Smashed/steuerberater-autopilot/issues) an: Was war der Fall, was hat der Skill vorgeschlagen, was wäre richtig? Bitte ohne echte Namen, Beträge und Belege, Issues sind öffentlich.

## Datenschutz

Claude liest Rechnungs-Mails, Belege, Kontobewegungen und auf Wunsch Kalendertermine. Diese Daten gehen zur Verarbeitung an Anthropic. Der Ordner selbst liegt auf deinem Rechner. Details in [`references/datenschutz.md`](skills/steuerberater-autopilot/references/datenschutz.md).

## Aufbau

```
skills/steuerberater-autopilot/
  SKILL.md      Einstieg und Regeln
  routinen/     einrichtung, nacht, nachholen, abgleich, monatsabschluss, mahnungen, lernen
  references/   buchen, zahlungsanbieter, kleinunternehmer, bewirtung, portale, datenschutz
  scripts/      Ablage, Abgleich, Kontierung, DATEV-Datei, Mahnungen
  daten/        Konten, Steuerwerte, Anbieter
tests/          python3 -m unittest discover -s tests (Testdaten sind erfunden)
```

## Lizenz

MIT. Keine Steuer- oder Rechtsberatung. DATEV ist eine Marke der DATEV eG, Lexware, sevDesk, Stripe, PayPal und Shopify gehören ihren Inhabern. Dieses Projekt ist mit keinem davon verbunden.

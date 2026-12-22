# Rechnungen aus Portalen

Menüs ändern sich. Die Wege sind Startpunkte, keine festen Klickpfade. Nach drei erfolglosen Versuchen kommt das Portal auf die Liste.

- Nur Portale aus den Einstellungen, nur wenn der Browser dort schon angemeldet ist.
- Passwort, Code oder Captcha verlangt: nichts eingeben, auf die Liste.
- Vor dem Download `belege.py neu portal:NAME:NUMMER` fragen, danach merken.

| `portale` | Wo die Rechnung meist liegt | Wann |
|---|---|---|
| `amazon` | Meine Bestellungen, bei der Bestellung „Rechnung“. Marktplatz-Händler liefern sie manchmal später. | jede Nacht, Bestellungen der letzten 3 Tage |
| `meta` | Werbeanzeigenmanager, Abrechnung, Zahlungsaktivität | jede Nacht, letzte 3 Tage |
| `google-ads` | Abrechnung, Dokumente | 1. bis 5. des Monats |
| `linkedin` | Kampagnen-Manager, Abrechnung | 1. bis 5. des Monats |
| `adobe` | Adobe-Konto, Bestellungen und Rechnungen | 1. bis 5. des Monats und zum Abo-Tag |
| `openai` | platform.openai.com, Settings, Billing, Billing history, „View“ öffnet die Rechnung bei Stripe, dort „Rechnung herunterladen“ | 1. bis 5. des Monats und bei neuer Zahlung |
| `chatgpt` | Einstellungen, Abrechnung. Eigene Anmeldung, auch wenn die OpenAI-Plattform schon offen ist | 1. bis 5. des Monats |
| `telekom` | Kundencenter, Rechnung | einmal pro Woche |
| andere | im Kundenkonto nach „Rechnungen“ oder „Billing“ suchen | wie eingestellt |

## Beim ersten Mal einrichten

- **Anmelden:** Der eingebaute Browser der Claude-App hat eigene Anmeldungen, getrennt von Chrome. Der Mensch meldet sich je Portal einmal selbst an, auch mit Zwei-Faktor-Code.
- **Freigaben:** Viele Anbieter zeigen Rechnungen auf `invoice.stripe.com`. Diese Seite muss zusätzlich erlaubt werden, am besten dauerhaft. Fragt die App jedes Mal neu, geht das Portal nicht unbeaufsichtigt und kommt nachts auf die Liste.
- **Downloads:** Dateien landen im Download-Ordner. Er muss verbunden sein (Lesen genügt). Die neue Datei nach `eingang/` kopieren und vor dem Ablegen prüfen, ob Nummer und Betrag zur Seite passen. Ist sie nicht da, gilt die Rechnung als nicht geholt.
- „Rechnung“ laden, nicht „Zahlungsbeleg“.

Weitere Anbieter mit Namen auf dem Kontoauszug und Link stehen in `daten/anbieter.json`.

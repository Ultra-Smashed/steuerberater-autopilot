"""Gemeinsame Hilfen: Buchhaltungsordner, Zahlen, Datumswerte, Anbieter. Ohne Zusatzpakete."""
import json
import os
import re
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

HIER = Path(__file__).resolve().parent
MARKE = "einstellungen.json"
STANDARD = {
    "firma": "",
    "kleinunternehmer": False,
    "gruendungsjahr": "",        # nur Kleinunternehmer, z. B. 2027: dann gilt die kleinere Grenze
    "vorjahresumsatz": "",       # nur Kleinunternehmer: Einnahmen im Jahr vor dem Startmonat, in Euro
    "umsatz_vor_start": "",      # nur Kleinunternehmer: Einnahmen im Startjahr vor dem Startmonat, in Euro
    "portale": [],               # z. B. amazon, meta, adobe
    "kalender": True,            # Anlass und Teilnehmer für Bewirtungen suchen
    "steuerberater_mail": "",
    "mail_tage": 3,              # wie weit die Nachtschicht im Postfach zurückschaut
    "auslagen_an": [],           # wem die Firma Auslagen erstattet, z. B. Name des Inhabers
    # Buchen (Etappe 2)
    "rechtsform": "einzel",      # einzel (auch Freiberufler) oder kapital (GmbH, UG)
    "skr": "03",                 # 03 oder 04
    "buchungsweise": "zahlung",  # zahlung (EÜR) oder rechnung (Bilanz: Rechnung und Zahlung getrennt)
    "startmonat": "",            # ab hier wird gebucht, z. B. 2027-01
    "wj_beginn": "01-01",        # Monat-Tag
    "sachkontenlaenge": 4,
    "beraternummer": "",         # von der Kanzlei, leer = Platzhalter
    "mandantennummer": "",
    "bankkonten": [],            # bei mehreren Konten ORDNER=KONTO, z. B. giro=1800
    "zahlungen_exportieren": True,  # nein, wenn die Kanzlei die Bank selbst einspielt
    # Zahlungsanbieter (stripe, paypal, shopify), je Eintrag ANBIETER=SATZ
    "verkaufssteuer": [],        # 19, 7 oder 0, wenn nichts Genaueres vorliegt
    "produktsteuer": [],         # WORT=SATZ, Wort aus der Beschreibung, z. B. E-Book=7
    "verkaufsart": [],           # ANBIETER=ware, digital oder dienstleistung, nur für Kunden im Ausland nötig
    "oss": "",                   # ja: Steuer des Ziellands für private EU-Kunden, nein: deutsche Steuer
    "gebuehrensteuer": [],       # wie auf der Gebührenrechnung: 0, 19, rc-eu oder rc-drittland
    # Mahnungen
    "zahlungsziel_tage": 14,     # wenn auf der Rechnung kein Datum steht
    "eigene_konten": [],         # Namen für Umbuchungen, z. B. eigener Name, Tagesgeld
}


def ende(text):
    sys.exit(f"Fehler: {text}")


def ordner():
    """Buchhaltungsordner: Umgebungsvariable BUCHHALTUNG, sonst aktueller Ordner oder einer darüber."""
    if os.environ.get("BUCHHALTUNG"):
        p = Path(os.environ["BUCHHALTUNG"]).expanduser()
        if not (p / MARKE).exists():
            ende(f"In {p} liegt keine {MARKE}. Erst belege.py einrichten.")
        return p
    for p in [Path.cwd(), *Path.cwd().parents]:
        if (p / MARKE).exists():
            return p
    ende(f"Kein Buchhaltungsordner gefunden (keine {MARKE}). BUCHHALTUNG=PFAD setzen oder belege.py einrichten PFAD.")


def laden(pfad, standard):
    if not pfad.exists():
        return standard
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except json.JSONDecodeError as f:
        # Nie still mit leerem Stand weitermachen: das würde beim Speichern alles überschreiben.
        ende(f"{pfad} ist beschädigt ({f}). Bitte nicht überschreiben, erst ansehen.")


def speichern(pfad, daten):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(pfad.name + ".neu")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, pfad)


def einstellungen(wurzel):
    e = dict(STANDARD)
    e.update(laden(wurzel / MARKE, {}))
    return e


def cent(text):
    """'1.234,56' / '-12,90' / '1,234.56' / '12.90 EUR' -> Cent als ganze Zahl. None, wenn unlesbar."""
    if isinstance(text, bool) or text is None:
        return None
    if isinstance(text, int):
        return text * 100
    s = re.sub(r"[\s\u00a0\u202f'€$£]|EUR|USD|GBP|CHF", "", str(text)).replace("−", "-")
    neg = s.startswith("-") or s.endswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("-+()")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if s.count(",") == 1 else s.replace(",", "")
    elif s.count(".") > 1 or re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", s):
        s = s.replace(".", "")
    try:
        c = int((Decimal(s) * 100).quantize(Decimal(1), rounding="ROUND_HALF_UP"))
    except (InvalidOperation, ValueError):
        return None
    return -c if neg else c


def eur(c, waehrung="EUR"):
    t = f"{abs(c) / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if c < 0 else ''}{t} {'€' if waehrung == 'EUR' else waehrung}"


def datum(text):
    s = str(text or "").strip()
    m = re.match(r"(\d{4})-?(\d{2})-?(\d{2})(?!\d)", s)
    try:
        if m:
            return date(int(m[1]), int(m[2]), int(m[3]))
        s = s.split()[0] if s else ""
        for fmt in ("%d.%m.%Y", "%d.%m.%y", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
    except ValueError:
        pass
    return None


def tag(d):
    return d.strftime("%d.%m.%Y")


FUELL = set("""gmbh und the inc ltd llc sarl kg ag ug mbh ohg gbr limited co lastschrift sepa kartenzahlung karte
debit visa mastercard zahlung payment einzug ref rechnung invoice rechnungsnr rechnungsnummer kundennr paypal europe
ihr ihre einkauf bei von vom der die das für eur gutschrift überweisung dauerauftrag deutschland germany ireland
international com www abo monat danke nr re""".split())


def woerter(text):
    return {w for w in re.findall(r"[a-zäöüß0-9]{2,}", (text or "").lower())
            if w not in FUELL and not w.isdigit()}


def anbieter():
    return json.loads((HIER.parent / "daten" / "anbieter.json").read_text(encoding="utf-8"))["anbieter"]


def anbieter_von(text, liste=None):
    t = " " + re.sub(r"[^a-zäöüß0-9]+", " ", (text or "").lower()) + " "
    for a in liste if liste is not None else anbieter():
        if any(f" {x} " in t for x in a["aliase"]):
            return a
    return None


def optionen(args, werte=(), schalter=()):
    """Kleiner Parser: gibt (freie Argumente, dict) zurück."""
    frei, o, i = [], {}, 0
    while i < len(args):
        a = args[i]
        if a.startswith("--"):
            n = a[2:]
            if n in schalter:
                o[n] = True
            elif n in werte and i + 1 < len(args):
                o[n] = args[i + 1]
                i += 1
            else:
                ende(f"Unbekannt oder ohne Wert: {a}")
        else:
            frei.append(a)
        i += 1
    return frei, o

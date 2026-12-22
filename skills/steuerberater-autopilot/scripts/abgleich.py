#!/usr/bin/env python3
"""Steuerberater-Autopilot: Kontobewegungen mit Belegen abgleichen.

Liest alle CSV-Exporte in bank/ (ein Unterordner je Konto, wenn es mehrere gibt). Überlappende
Exporte sind kein Problem. Exporte von Stripe, PayPal und Shopify Payments erkennt das Script am Aufbau.

  umsaetze [JJJJ-MM]            eingelesene Kontobewegungen als JSON (zum Prüfen)
  monat JJJJ-MM                 abgleichen, schreibt JJJJ-MM/abgleich.json und JJJJ-MM/offen.md
  entscheiden UMSATZ-ID privat|umbuchung|kein-beleg [GRUND]
  entscheiden UMSATZ-ID beleg BELEG-ID [BELEG-ID ...]
  entscheiden UMSATZ-ID zuruecknehmen
"""
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from datetime import date
from itertools import combinations

import anbieterexport as ax
import gemeinsam as g

DATUM = ("buchungstag", "buchungsdatum", "datum", "date", "completed date", "booking date", "valuta", "wertstellung", "value date")
BETRAG = ("betrag", "amount", "umsatz", "betrag (eur)", "betrag (€)", "amount (eur)", "betrag in eur")
SOLL = ("soll", "belastung", "debit")
HABEN = ("haben", "gutschrift", "credit")
NAME = ("beguenstigter/zahlungspflichtiger", "begünstigter/zahlungspflichtiger", "name zahlungsbeteiligter",
        "zahlungsempfänger*in", "zahlungsempfänger", "zahlungsempfaenger", "empfänger", "empfaenger", "begünstigter",
        "auftraggeber / begünstigter", "auftraggeber/empfänger", "payee", "partner name", "gegenkonto name",
        "auftraggeber", "zahlungspflichtige*r", "zahlungspflichtiger", "name")
ZWECK = ("verwendungszweck", "payment reference", "zweck", "beschreibung", "description", "buchungstext", "vorgang")
WAEHRUNG = ("währung", "waehrung", "currency")
STATUS = ("status", "umsatzstatus", "info")


def spalte(kopf, namen):
    k = [x.strip().lower().strip('"') for x in kopf]
    for n in namen:
        if n in k:
            return k.index(n)
    for n in namen:
        for i, x in enumerate(k):
            if x.startswith(n + " "):
                return i
    return None


def csv_lesen(pfad):
    """Gibt (Umsätze, Zahl nicht lesbarer Zeilen) zurück."""
    roh = pfad.read_bytes()
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252", errors="replace")
    best = None
    for t in ";,\t":
        zeilen = list(csv.reader(io.StringIO(text, newline=""), delimiter=t))
        for i, r in enumerate(zeilen[:40]):
            if spalte(r, DATUM) is not None and (spalte(r, BETRAG) is not None or spalte(r, SOLL) is not None):
                best = (zeilen, i)
                break
        if best:
            break
    if not best:
        g.ende(f"{pfad.name}: keine Kopfzeile mit Datum und Betrag gefunden. Bitte den CSV-Export der Bank nehmen.")
    zeilen, i = best
    kopf = zeilen[i]
    sp = {n: spalte(kopf, v) for n, v in dict(d=DATUM, b=BETRAG, s=SOLL, h=HABEN, w=WAEHRUNG, st=STATUS).items()}
    namen = [j for j in (spalte(kopf, (n,)) for n in NAME) if j is not None]
    zwecke = list(dict.fromkeys(j for j in (spalte(kopf, (n,)) for n in ZWECK) if j is not None))
    out, unlesbar = [], 0
    for r in zeilen[i + 1:]:
        if not any(x.strip() for x in r):
            continue
        w = lambda n: r[sp[n]].strip() if sp[n] is not None and sp[n] < len(r) else ""
        d = g.datum(w("d"))
        if w("b"):
            c = g.cent(w("b"))
        elif w("s") or w("h"):
            s, h = g.cent(w("s") or "0"), g.cent(w("h") or "0")
            c = None if s is None or h is None else abs(h) - abs(s)
        else:
            c = None
        if re.search(r"vorgemerkt|pending|reverted|declined", w("st"), re.I):
            continue
        if not d or c is None:
            unlesbar += 1
            continue
        if c == 0:
            continue
        # DKB und andere haben zwei Namensspalten: bei Ausgängen zählt der Empfänger, bei Eingängen der Zahler
        nn = [(kopf[j].lower(), r[j].strip()) for j in dict.fromkeys(namen) if j < len(r) and r[j].strip()]
        if len(nn) > 1 and c > 0:
            nn.sort(key=lambda x: not re.match(r"(zahlungspflichtig|auftraggeber$)", x[0]))
        out.append({"datum": d.isoformat(), "betrag_cent": c, "waehrung": w("w").upper() or "EUR",
                    "name": nn[0][1] if nn else "",
                    "zweck": " ".join(r[j].strip() for j in zwecke if j < len(r))[:300]})
    return out, unlesbar


def umsaetze(w):
    """Alle Exporte zusammen. Dieselbe Bewegung in zwei Exporten zählt einmal, zwei gleiche in einem Export zweimal."""
    gesamt, unlesbar, anbieter = Counter(), {}, {}
    for p in sorted((w / "bank").rglob("*")):
        if p.suffix.lower() != ".csv":
            continue
        x = ax.lesen(p)
        if x:
            anbieter.setdefault(x[0], []).extend(x[1])
            if x[2]:
                unlesbar[p.relative_to(w).as_posix()] = x[2]
            continue
        konto = p.parent.name if p.parent != w / "bank" else ""
        if konto in ax.NAMEN:
            konto += "-bank"
        rows, n = csv_lesen(p)
        if n:
            unlesbar[p.relative_to(w).as_posix()] = n
        z = Counter((konto, u["datum"], u["betrag_cent"], u["waehrung"], u["name"], u["zweck"]) for u in rows)
        for k, v in z.items():
            gesamt[k] = max(gesamt[k], v)
    out = []
    for k, v in sorted(gesamt.items()):
        for n in range(v):
            uid = "U-" + hashlib.sha256("|".join(map(str, (*k, n))).encode()).hexdigest()[:10]
            out.append(dict(zip(("konto", "datum", "betrag_cent", "waehrung", "name", "zweck"), k), id=uid))
    return out + ax.zusammen(anbieter), unlesbar


OHNE_RECHNUNG = (
    (r"finanzamt|bundeskasse|steuerkasse", "Steuerzahlung: Bescheid oder Voranmeldung ablegen"),
    (r"krankenkasse|techniker kranken|barmer|\baok\b|\bdak\b|rentenversicherung", "Sozialversicherung: Beitragsbescheid ablegen, oft privat"),
    (r"kontoführung|entgeltabschluss|abschluss per|bankentgelt", "Bankgebühr: meist genügt der Kontoauszug"),
    (r"bargeldauszahlung|geldautomat|\bga nr", "Bargeld: Wofür? Barbelege ablegen"),
    (r"\blohn\b|\bgehalt\b", "Gehalt: Lohnabrechnung"),
)


def anbieterschluessel(text, liste):
    a = g.anbieter_von(text, liste)
    return a["name"] if a else None


def bewerten(u, b, liste):
    """(Punkte, sicher?, Grund) oder None, wenn Umsatz und Beleg nicht zusammenpassen."""
    richtung = -1 if b["art"] == "eingang" else 1
    soll = richtung * b["brutto_cent"]           # erwartete Kontobewegung
    ist = u["betrag_cent"]
    if soll * ist <= 0:
        return None
    ut = f"{u['name']} {u['zweck']}"
    au, ab = anbieterschluessel(ut, liste), anbieterschluessel(b["lieferant"], liste)
    name = bool(g.woerter(ut) & g.woerter(b["lieferant"])) or (au is not None and au == ab)
    nr = re.sub(r"\W", "", b["nummer"]).lower()
    nummer = len(nr) >= 5 and nr in re.sub(r"\W", "", ut).lower()
    tage = (g.datum(u["datum"]) - g.datum(b["datum"])).days   # > 0: nach der Rechnung bezahlt
    if not (-40 <= tage <= 60 or nummer):
        return None
    if u.get("typ") and not (name or nummer):    # Shopverkauf nie nur über den Betrag einer Rechnung zuordnen
        return None
    nah = 1 - min(abs(tage), 100) / 100
    if b["waehrung"] == u["waehrung"]:
        if soll == ist:
            if nummer:
                return 100 + nah, True, "Betrag und Rechnungsnummer"
            if name and -7 <= tage <= 20:
                return 90 + nah, True, "Betrag und Name"
            if name:
                return 60 + nah, False, f"Betrag und Name passen, aber {abs(tage)} Tage Abstand"
            if abs(tage) <= 20:
                return 30 + nah, False, "nur der Betrag passt, der Name nicht"
            return None
        anteil = ist / soll
        if (name or nummer) and 0.965 <= anteil < 1 and -7 <= tage <= 40:
            return 40 + nah, False, f"{eur_diff(soll, ist)} weniger als die Rechnung (Skonto?)"
        if name and 1 < anteil <= 1.2 and abs(tage) <= 3:
            return 35 + nah, False, f"{eur_diff(soll, ist)} mehr als der Beleg (Trinkgeld?)"
        return None
    if (name or nummer) and abs(tage) <= 10 and 0.5 <= ist / soll <= 1.6:
        return 50 + nah, False, f"Fremdwährung: Beleg {g.eur(abs(b['brutto_cent']), b['waehrung'])}, Konto {g.eur(abs(ist))}"
    return None


def eur_diff(a, b):
    return g.eur(abs(abs(a) - abs(b)))


def auszahlungen(ums, erg):
    """Auszahlungen und Aufladungen der Anbieter mit der Buchung auf dem Bankkonto verbinden: beide sind Umbuchungen."""
    muster = {"stripe": r"stripe", "paypal": r"paypal", "shopify": r"shopify|stripe"}
    bank = [u for u in ums if "typ" not in u and u["id"] not in erg]
    def kandidaten(x, exakt):
        for b in bank:
            tage = (g.datum(b["datum"]) - g.datum(x["datum"])).days
            if b["id"] not in erg and b["waehrung"] == x["waehrung"] and -3 <= tage <= 10 and b["betrag_cent"] * x["betrag_cent"] < 0 \
                    and re.search(muster[x["konto"]], f"{b['name']} {b['zweck']}", re.I) and (not exakt or b["betrag_cent"] == -x["betrag_cent"]):
                yield abs(tage), b["id"], b
    offen = [u for u in ums if u.get("typ") == "auszahlung" and u["id"] not in erg]
    for exakt in (True, False):
        for x in offen:
            k = sorted(kandidaten(x, exakt), key=lambda t: t[:2]) if x["id"] not in erg and (exakt or x["berechnet"]) else []
            if not k or (not exakt and len(k) != 1):
                continue
            b, n = k[0][2], ax.NAMEN[x["konto"]]
            grund = "" if exakt else f"{n} meldet {g.eur(abs(x['betrag_cent']))}, auf dem Konto sind es {g.eur(abs(b['betrag_cent']))}. Fehlen Zahlungen im Export?"
            for u in (x, b):
                erg[u["id"]] = {"status": "umbuchung", "belege": [], "grund": grund or f"Auszahlung oder Aufladung {n}"}
            erg[x["id"]].update(betrag_cent=-b["betrag_cent"], abweichung=not exakt)
            erg[b["id"]]["abweichung"] = not exakt
    for x in offen:
        if x["id"] not in erg:
            erg[x["id"]] = {"status": "umbuchung", "belege": [], "abweichung": True, "grund": "Auszahlung auf dem Bankkonto nicht gefunden"}


def gebuehrenrechnungen(ums, belege):
    """Monatliche Gebührenrechnung eines Anbieters erkennen: {Beleg-ID: (anbieter, monat)}. Die Gebühren sind schon abgezogen."""
    summe = Counter()
    for u in ums:
        if u.get("gebuehr_cent") and u["waehrung"] == "EUR":
            summe[u["konto"], u["datum"][:7]] += u["gebuehr_cent"]
    out = {}
    for b in belege:
        for (a, m), c in summe.items():
            tage = (g.datum(b["datum"]) - g.datum(m + "-01")).days
            if b["art"] == "eingang" and a in b["lieferant"].lower() and b["brutto_cent"] == c and 0 <= tage <= 45 and (a, m) not in out.values():
                out[b["id"]] = (a, m)
                break
    return out


def gesperrt(w):
    """Verkäufe, die schon in einer Sammelbuchung an die Kanzlei gingen: nicht mehr einzeln zuordnen."""
    return {i.split(":")[1] for x in g.laden(w / "exporte.json", []) for s in x.get("sammel", {}).values()
            for i in s if not i.startswith("gebuehr")}


def abgleichen(ums, belege, entscheidungen, liste, fest=()):
    """Vergibt jeden Beleg höchstens einmal, die besten Paare zuerst. Gibt {umsatz_id: Ergebnis} zurück."""
    nach_id = {b["id"]: b for b in belege}
    erg, weg = {}, set()
    for u in ums:
        e = entscheidungen.get(u["id"])
        if not e:
            continue
        if e["art"] == "beleg":
            erg[u["id"]] = {"status": "klar", "belege": e["belege"], "grund": "von dir zugeordnet"}
            weg.update(e["belege"])
        else:
            erg[u["id"]] = {"status": e["art"], "belege": [], "grund": e.get("grund", "")}
    auszahlungen(ums, erg)
    weg.update(gebuehrenrechnungen(ums, belege))
    for u in ums:
        if u["id"] not in erg and (u["id"] in fest or u.get("typ") in ("gebuehr", "umrechnung")):
            erg[u["id"]] = {"status": "sammel", "belege": [], "grund": ""}
    offen = [u for u in ums if u["id"] not in erg and u.get("typ") != "klaeren"]
    paare = []
    for u in offen:
        for b in belege:
            if b["id"] in weg:
                continue
            x = bewerten(u, b, liste)
            if x:
                paare.append((x[0], u["id"], b["id"], x))
    paare.sort(key=lambda p: (-p[0], p[1], p[2]))
    # Schwache Treffer erst nach den Sammelzahlungen vergeben
    def vergeben(grenze_oben, grenze_unten):
        for punkte, uid, bid, x in paare:
            if grenze_unten <= punkte < grenze_oben and uid not in erg and bid not in weg:
                erg[uid] = {"status": "klar" if x[1] else "pruefen", "belege": [bid], "grund": x[2]}
                weg.add(bid)
    vergeben(1000, 50)
    for u in offen:                              # eine Zahlung für mehrere Rechnungen
        if u["id"] in erg:
            continue
        ut = f"{u['name']} {u['zweck']}"
        au = anbieterschluessel(ut, liste)
        kand = [b for b in belege if b["id"] not in weg and b["waehrung"] == u["waehrung"]
                and (g.woerter(ut) & g.woerter(b["lieferant"]) or (au and au == anbieterschluessel(b["lieferant"], liste)))
                and -7 <= (g.datum(u["datum"]) - g.datum(b["datum"])).days <= 60][:14]
        for n in (2, 3, 4):
            treffer = [k for k in combinations(kand, n)
                       if sum((-1 if b["art"] == "eingang" else 1) * b["brutto_cent"] for b in k) == u["betrag_cent"]]
            if len(treffer) == 1:
                ids = [b["id"] for b in treffer[0]]
                erg[u["id"]] = {"status": "pruefen", "belege": ids, "grund": f"eine Zahlung für {n} Belege"}
                weg.update(ids)
                break
            if treffer:
                break
    vergeben(50, 0)
    for u in ums:
        if u["id"] not in erg:
            erg[u["id"]] = {"status": "sammel" if u.get("typ") in ("verkauf", "erstattung") else "fehlt", "belege": [], "grund": ""}
    return erg, [b for b in belege if b["id"] not in weg and b["id"] in nach_id]


def tipp(u, e, liste):
    t = f"{u['name']} {u['zweck']}"
    low = t.lower()
    if u.get("typ") == "klaeren":
        return f"Bei {ax.NAMEN[u['konto']]} nachsehen, was das ist (Einbehalt, Anpassung, Umrechnung?)"
    for k in e["eigene_konten"]:
        if k.lower() in low:
            return "Umbuchung zwischen eigenen Konten?"
    if u["betrag_cent"] < 0 and any(k.lower() in u["name"].lower() for k in e["auslagen_an"]):
        wofuer = u["zweck"] if u["zweck"].strip().lower() not in ("", "n/a") else "Zweck unbekannt"
        return f"Auslage oder privat? Kassenbon ablegen: {wofuer}"
    for muster, text in OHNE_RECHNUNG:
        if re.search(muster, low):
            return text
    if re.search(r"\b(stripe|shopify|paypal)\b", low) and u["betrag_cent"] > 0:
        return "Sammelauszahlung: Export beim Zahlungsanbieter laden, siehe references/zahlungsanbieter.md"
    a = g.anbieter_von(t, liste)
    if a:
        return f"{a['wo']}: {a['link']}"
    return "Kunde: Rechnung ablegen" if u["betrag_cent"] > 0 else "Nicht gefunden, Anbieter anschreiben oder Foto ablegen"


def zelle(t):
    return re.sub(r"\s+", " ", t.replace("|", "/")).strip()


def monat(w, m):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m):
        g.ende("Monat als JJJJ-MM angeben.")
    liste, e = g.anbieter(), g.einstellungen(w)
    ums, unlesbar = umsaetze(w)
    belege = g.laden(w / "belege.json", [])
    erg, frei = abgleichen(ums, belege, g.laden(w / "entscheidungen.json", {}), liste, gesperrt(w))
    im = [{**u, **erg[u["id"]]} for u in ums if u["datum"].startswith(m)]
    nach_id = {b["id"]: b for b in belege}
    for u in im:
        if u["status"] == "fehlt":
            u["tipp"] = tipp(u, e, liste)
    ohne = [b for b in frei if b["datum"].startswith(m)]
    konten = sorted({u["konto"] for u in ums})
    ohne_bew = [k or "Konto" for k in konten if not any(u["konto"] == k for u in im)]
    tage = [u["datum"] for u in ums]
    warn = [f"{n} Zeilen in {p} nicht lesbar, bitte ansehen" for p, n in unlesbar.items()]
    if not ums:
        warn.append("Keine Kontobewegungen: Es liegt kein CSV-Export in bank/")
    elif not im:
        warn.append(f"Keine Kontobewegungen im Monat {m}. Fehlt der Export?")
    else:
        warn += [f"{k}: keine Bewegungen im Monat {m}. Fehlt der Export?" for k in ohne_bew]
        warn += [u["grund"] for u in im if u.get("abweichung") and u.get("typ")]
        if max(tage)[:7] == m and date.today().isoformat()[:7] > m:
            warn.append(f"Der Export endet am {g.tag(g.datum(max(tage)))}. Ist der Monat vollständig?")
    z = Counter(u["status"] for u in im)
    res = {"monat": m, "bewegungen": len(im), "klar": z["klar"], "pruefen": z["pruefen"], "fehlt": z["fehlt"],
           "sammel": z["sammel"], "ohne_beleg_ok": z["privat"] + z["umbuchung"] + z["kein-beleg"], "belege_ohne_zahlung": len(ohne), "warnungen": warn}
    g.speichern(w / m / "abgleich.json", {**res, "umsaetze": im, "belege_ohne_zahlung_liste": ohne})

    def zeile(u, rest):
        return f"| {g.tag(g.datum(u['datum']))} | {g.eur(u['betrag_cent'], u['waehrung'])} | {zelle(u['name'] or u['zweck'][:40])} | {zelle(rest)} | {u['id']} |"
    kopf = "| Datum | Betrag | Wer | {} | ID |\n|---|---:|---|---|---|"
    t = [f"# Offen im {m}", "", f"{len(im)} Bewegungen · {z['klar']} klar · {z['pruefen']} prüfen · {z['fehlt']} ohne Beleg", ""]
    if warn:
        t += ["**Achtung**", ""] + [f"- {x}" for x in warn] + [""]
    sammel = [u for u in im if u.get("typ") in ("verkauf", "erstattung", "gebuehr") or u.get("gebuehr_cent")]
    if sammel:
        t += ["## Zahlungsanbieter", "", "| Anbieter | Verkäufe | Summe | Erstattungen | Gebühren |", "|---|---:|---:|---:|---:|"]
        for a in sorted({u["konto"] for u in sammel}):
            for wg in sorted({u["waehrung"] for u in sammel if u["konto"] == a}):
                x = [u for u in sammel if u["konto"] == a and u["waehrung"] == wg]
                s = lambda typ: g.eur(sum(u["betrag_cent"] for u in x if u["typ"] == typ), wg)
                t.append(f"| {ax.NAMEN[a]} | {sum(u['typ'] == 'verkauf' for u in x)} | {s('verkauf')} | {s('erstattung')} | {g.eur(sum(u['gebuehr_cent'] for u in x), wg)} |")
        t.append("")
    fehlt = [u for u in im if u["status"] == "fehlt"]
    if fehlt:
        t += ["## Beleg fehlt", "", kopf.format("Wo suchen")] + [zeile(u, u["tipp"]) for u in fehlt] + [""]
    pruef = [u for u in im if u["status"] == "pruefen"]
    if pruef:
        t += ["## Bitte prüfen", "", kopf.format("Zuordnung")]
        t += [zeile(u, f"{', '.join(nach_id[b]['datei'].split('/')[-1] for b in u['belege'])} ({u['grund']})") for u in pruef] + [""]
    if ohne:
        t += ["## Beleg da, Zahlung nicht gefunden", "", "Noch nicht bezahlt, bar bezahlt oder über ein anderes Konto?", ""]
        t += [f"- {g.tag(g.datum(b['datum']))} · {b['lieferant']} · {g.eur(b['brutto_cent'], b['waehrung'])}"
              f"{' (deine Rechnung, noch offen?)' if b['art'] == 'ausgang' else ''} · {b['id']}" for b in ohne] + [""]
    if not (fehlt or pruef or ohne or warn):
        t += ["Nichts offen.", ""]
    (w / m / "offen.md").write_text("\n".join(t), encoding="utf-8")
    return res


def cmd_monat(args):
    if len(args) != 1:
        g.ende("Aufruf: monat JJJJ-MM")
    print(json.dumps(monat(g.ordner(), args[0]), ensure_ascii=False, indent=2))


def cmd_umsaetze(args):
    ums, unlesbar = umsaetze(g.ordner())
    print(json.dumps({"unlesbar": unlesbar, "umsaetze": [u for u in ums if not args or u["datum"].startswith(args[0])]},
                     ensure_ascii=False, indent=2))


def cmd_entscheiden(args):
    if len(args) < 2:
        g.ende("Aufruf: entscheiden UMSATZ-ID privat|umbuchung|kein-beleg|beleg|zuruecknehmen ...")
    w, uid, art = g.ordner(), args[0], args[1]
    if uid not in {u["id"] for u in umsaetze(w)[0]}:
        g.ende(f"Kontobewegung {uid} gibt es nicht.")
    alle = g.laden(w / "entscheidungen.json", {})
    if art == "zuruecknehmen":
        alle.pop(uid, None)
    elif art == "beleg":
        da = {b["id"] for b in g.laden(w / "belege.json", [])}
        if not args[2:] or not set(args[2:]) <= da:
            g.ende("Beleg-ID fehlt oder gibt es nicht.")
        for k, v in alle.items():
            if k != uid and set(v.get("belege", [])) & set(args[2:]):
                g.ende(f"Der Beleg ist schon {k} zugeordnet. Erst dort zurücknehmen.")
        alle[uid] = {"art": art, "belege": args[2:]}
    elif art in ("privat", "umbuchung", "kein-beleg"):
        alle[uid] = {"art": art, "grund": " ".join(args[2:])}
    else:
        g.ende(f"Unbekannt: {art}")
    g.speichern(w / "entscheidungen.json", alle)
    print("Gespeichert.")


if __name__ == "__main__":
    f = globals().get("cmd_" + sys.argv[1]) if len(sys.argv) > 1 else None
    if not f:
        print(__doc__)
        sys.exit(1)
    f(sys.argv[2:])

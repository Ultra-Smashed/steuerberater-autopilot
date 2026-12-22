"""Exporte von Stripe, PayPal und Shopify Payments lesen. Kein eigener Befehl, wird von abgleich.py benutzt.

Jede Zeile wird eine Bewegung auf dem Konto des Anbieters: betrag_cent = brutto, gebuehr_cent > 0 = Kosten.
typ: verkauf | erstattung | gebuehr | auszahlung | umrechnung | klaeren | "" (normale Zahlung, z. B. Einkauf mit PayPal)
Spalten nach den Beschreibungen der Anbieter, Stand Dezember 2026.
"""
import csv
import hashlib
import io
import re
from collections import Counter
from datetime import date

import gemeinsam as g

NAMEN = {"stripe": "Stripe", "paypal": "PayPal", "shopify": "Shopify"}
STRIPE = {"charge": "verkauf", "partial_capture_reversal": "verkauf", "refund": "erstattung", "refund_failure": "erstattung",
          "dispute": "erstattung", "dispute_reversal": "erstattung", "fee": "gebuehr", "payout": "auszahlung",
          "payout_reversal": "auszahlung"}
SHOPIFY = {"charge": "verkauf", "refund": "erstattung", "refund_failure": "erstattung", "chargeback": "erstattung",
           "chargeback won": "erstattung", "payout": "auszahlung"}
P = {"datum": ("datum", "date"), "zeit": ("uhrzeit", "time"), "name": ("name",), "typ": ("beschreibung", "typ", "type", "description"),
     "status": ("status",), "waehrung": ("währung", "currency"), "brutto": ("brutto", "gross"), "netto": ("netto", "net"),
     "id": ("transaktionscode", "transaction id"), "bezug": ("zugehöriger transaktionscode", "reference txn id"),
     "nummer": ("rechnungsnummer", "invoice number"), "wirkung": ("auswirkung auf guthaben", "balance impact"),
     "land": ("ländervorwahl", "land", "country code"), "betreff": ("betreff", "artikelbezeichnung", "subject", "item title")}


def tabelle(pfad, spalten=5):
    roh = pfad.read_bytes()
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252", errors="replace")
    for t in ",;\t":
        z = list(csv.reader(io.StringIO(text, newline=""), delimiter=t))
        for i, r in enumerate(z[:10]):
            k = [x.strip().lower() for x in r]
            if len(k) >= spalten:
                yield k, [x for x in z[i + 1:] if any(c.strip() for c in x)]


def lesen(pfad):
    """(anbieter, Zeilen, Zahl nicht lesbarer Zeilen) oder None, wenn es kein Export eines Anbieters ist."""
    for kopf, zeilen in tabelle(pfad):
        s = set(kopf)
        dicts = [dict(zip(kopf, (c.strip() for c in r))) for r in zeilen]
        if {"reporting_category", "gross", "net"} <= s:
            if "balance_transaction_id" not in s:
                g.ende(f"{pfad.name}: Das ist die Zusammenfassung von Stripe. Bitte den Bericht mit einzelnen Zeilen laden (Itemized).")
            return ("stripe", *_stripe(dicts))
        if {"transaction date", "type", "amount", "fee", "net", "order"} <= s:
            return ("shopify", *_shopify(dicts))
        if s & set(P["brutto"]) and s & set(P["netto"]) and s & set(P["id"]):
            return ("paypal", *_paypal(dicts, pfad.name))
    return None


def zeile(schl, d, brutto, netto, waehrung, typ, name="", zweck="", land="", auszahlung="", auszahlung_am=""):
    return {"schluessel": schl, "datum": d.isoformat(), "betrag_cent": brutto, "gebuehr_cent": brutto - netto, "waehrung": waehrung.upper(),
            "typ": typ, "name": name, "zweck": re.sub(r"\s+", " ", zweck).strip()[:300], "land": land.upper(), "auszahlung": auszahlung,
            "auszahlung_am": auszahlung_am, "bezug": ""}


def _stripe(rows):
    out, schlecht = [], 0
    for r in rows:
        d, b, n = g.datum(r.get("created") or r.get("created_utc")), g.cent(r["gross"]), g.cent(r["net"])
        if not d or b is None or n is None or not r["balance_transaction_id"]:
            schlecht += 1
            continue
        kat = r["reporting_category"].lower()
        am = g.datum(r.get("automatic_payout_effective_at") or r.get("automatic_payout_effective_at_utc"))
        out.append(zeile(r["balance_transaction_id"], d, b, n, r.get("currency") or "EUR", STRIPE.get(kat, "klaeren"),
                         r.get("customer_name") or r.get("customer_description") or "",
                         " ".join((kat, r.get("invoice_number", ""), r.get("description", ""))),
                         r.get("customer_address_country") or r.get("country") or r.get("card_country") or "",
                         r.get("automatic_payout_id", ""), am.isoformat() if am else ""))
        out[-1]["bezug"] = r.get("charge_id", "")
    return out, schlecht


def _shopify(rows):
    out, schlecht, z = [], 0, Counter()
    for r in rows:
        d, b, n = g.datum(r["transaction date"]), g.cent(r["amount"]), g.cent(r["net"])
        f = g.cent(r["fee"] or "0")
        if not d or b is None or n is None or f is None:
            schlecht += 1
            continue
        kat = r["type"].lower().replace("_", " ")
        kat = "refund_failure" if kat == "refund failure" else kat
        if kat in ("refund", "chargeback") and b > 0:      # Vorzeichen ist bei Shopify nicht dokumentiert
            b, n = -b, -b - abs(f)
        k = (r["transaction date"], kat, r["order"], b, n)
        z[k] += 1
        bezahlt = r.get("payout status", "").lower() in ("paid", "deposited", "in transit", "in_transit")
        am = g.datum(r.get("payout date"))
        out.append(zeile("|".join(map(str, (*k, z[k]))), d, b, n, r.get("currency") or "EUR", SHOPIFY.get(kat, "klaeren"),
                         "", f"{kat} Bestellung {r['order']}", "",
                         (r.get("payout id") or (am.isoformat() if am else "")) if bezahlt else "", am.isoformat() if am and bezahlt else ""))
    return out, schlecht


def _paypal_datum(rows, sp, name):
    werte = [r[sp] for r in rows]
    if not any("/" in w for w in werte):
        return g.datum
    teile = [tuple(map(int, w.split("/"))) for w in werte if re.fullmatch(r"\d+/\d+/\d{4}", w)]
    tag_zuerst, monat_zuerst = any(a > 12 for a, _, _ in teile), any(b > 12 for _, b, _ in teile)
    if tag_zuerst == monat_zuerst:
        g.ende(f"{name}: Tag und Monat sind nicht eindeutig. Bitte bei PayPal auf Deutsch stellen und neu exportieren.")

    def lesen_(w):
        try:
            a, b, j = map(int, w.split("/"))
            return date(j, b, a) if tag_zuerst else date(j, a, b)
        except ValueError:
            return None
    return lesen_


def _paypal_typ(t, brutto):
    t = t.lower()
    if re.search(r"währungsumrechnung|currency conversion", t):
        return "umrechnung"
    if re.search(r"bankgutschrift|abbuchung|bankeinzug|bankkonto|kreditkarteneinzahlung|bank deposit|card deposit|withdrawal", t):
        return "auszahlung"
    if re.search(r"rückzahlung|erstattung|rückbuchung|refund|chargeback|reversal|käuferschutz", t):
        return "erstattung" if brutto < 0 else ""
    if re.search(r"einbehalt|einbehaltung|freigabe|reserve|autorisierung|authorization|\bhold\b|kredit|darlehen|loan", t):
        return "klaeren"
    if re.search(r"gebühr|\bfee\b", t):
        return "gebuehr"
    return "verkauf" if brutto > 0 else ""


def _paypal(rows, name):
    if not rows:
        return [], 0
    sp = {k: next((n for n in v if n in rows[0]), None) for k, v in P.items()}
    if not sp["datum"] or not sp["waehrung"] or not sp["typ"]:
        g.ende(f"{name}: Bei PayPal fehlen Spalten. Gebraucht werden mindestens Datum, Beschreibung oder Typ, Währung, Brutto, Netto, "
               "Transaktionscode, Zugehöriger Transaktionscode.")
    lies = _paypal_datum(rows, sp["datum"], name)
    out, schlecht, umr = [], 0, []
    for r in rows:
        w = lambda k: r.get(sp[k], "") if sp[k] else ""
        if re.match(r"memo|keine|informat", w("wirkung"), re.I) or \
                re.match(r"ausstehend|abgelehnt|storniert|abgelaufen|entfernt|offen|pending|denied|voided|expired|removed|created|declined|cancel", w("status"), re.I):
            continue
        d, b, n = lies(w("datum")), g.cent(w("brutto")), g.cent(w("netto"))
        if not d or b is None or n is None or not w("id"):
            schlecht += 1
            continue
        typ = _paypal_typ(w("typ"), b)
        x = zeile(w("id"), d, b, n, w("waehrung") or "EUR", typ, w("name"), " ".join((w("typ"), w("nummer"), w("betreff"))),
                  w("land") if re.fullmatch(r"[A-Za-z]{2}", w("land")) else "")
        x["bezug"], x["zeit"] = w("bezug"), w("datum") + w("zeit")
        (umr if typ == "umrechnung" else out).append(x)
    # Fremdwährung: Zahlung und die zwei Umrechnungszeilen zu einer Eurobewegung zusammenfassen
    for x in out:
        if x["waehrung"] == "EUR" or not umr:
            continue
        netto = x["betrag_cent"] - x["gebuehr_cent"]
        paar = [u for u in umr if u["bezug"] and u["bezug"] in (x["schluessel"], x["bezug"])]
        fremd = [u for u in paar if u["waehrung"] == x["waehrung"] and u["betrag_cent"] == -netto]
        eur = [u for u in paar if u["waehrung"] == "EUR" and u["betrag_cent"] * netto > 0]
        if len(fremd) == 1 and len(eur) == 1 and netto:
            e = eur[0]["betrag_cent"]
            x["zweck"] = f"{x['zweck']} ({g.eur(x['betrag_cent'], x['waehrung'])})"
            x["betrag_cent"] = round(x["betrag_cent"] * e / netto)
            x["gebuehr_cent"] = x["betrag_cent"] - e
            x["waehrung"] = "EUR"
            umr = [u for u in umr if u is not fremd[0] and u is not eur[0]]
    # Übrig: Guthaben in Fremdwährung wurde getauscht. Zwei Zeilen ergeben einen Tausch, daraus wird die Kursdifferenz
    while umr:
        u = umr.pop(0)
        p = [v for v in umr if (u["waehrung"] == "EUR") != (v["waehrung"] == "EUR") and u["betrag_cent"] * v["betrag_cent"] < 0
             and (v["zeit"] == u["zeit"] or (u["bezug"] and u["bezug"] == v["bezug"]))]
        if len(p) != 1:
            out.append(dict(u, typ="klaeren"))
            continue
        umr = [v for v in umr if v is not p[0]]
        e, f = (u, p[0]) if u["waehrung"] == "EUR" else (p[0], u)
        out.append(dict(e, typ="umrechnung", fremd=[f["betrag_cent"], f["waehrung"]]))
    return out, schlecht


def zusammen(listen):
    """Exporte eines Anbieters zusammenführen: {anbieter: [zeilen]} -> Bewegungen, dieselbe Zeile zählt einmal."""
    out = []
    for a, alle in listen.items():
        je = {}
        for x in alle:
            alt = je.get(x["schluessel"])
            if not alt or (x["auszahlung"] and not alt["auszahlung"]):
                je[x["schluessel"]] = x
        rows = list(je.values())
        # Auszahlungen, die der Bericht nur als Kennung nennt
        gruppen = {}
        for x in rows:
            if x["auszahlung"] and x["auszahlung_am"] and x["typ"] != "auszahlung":
                gruppen.setdefault(x["auszahlung"], []).append(x)
        echte = [x for x in rows if x["typ"] == "auszahlung"]
        for pid, teile in sorted(gruppen.items()):
            summe = sum(x["betrag_cent"] - x["gebuehr_cent"] for x in teile)
            am = g.datum(teile[0]["auszahlung_am"])
            if summe and not any(e["betrag_cent"] == -summe and abs((g.datum(e["datum"]) - am).days) <= 5 for e in echte):
                rows.append(dict(zeile("auszahlung " + pid, am, -summe, -summe, teile[0]["waehrung"], "auszahlung", "", f"Auszahlung {pid}"), berechnet=True))
        for x in rows:
            u = {"konto": a, "datum": x["datum"], "betrag_cent": x["betrag_cent"], "waehrung": x["waehrung"],
                 "name": x["name"] or (NAMEN[a] if x["typ"] in ("auszahlung", "gebuehr", "umrechnung", "klaeren") else ""), "zweck": x["zweck"],
                 "id": "U-" + hashlib.sha256(f"{a}|{x['schluessel']}".encode()).hexdigest()[:10],
                 "typ": x["typ"], "gebuehr_cent": x["gebuehr_cent"], "land": x["land"], "nr": x["schluessel"], "berechnet": x.get("berechnet", False),
                 "bezug": x["bezug"], **({"fremd": x["fremd"]} if "fremd" in x else {})}
            if x["typ"] == "gebuehr":            # eigene Gebührenzeile: alles ist Gebühr
                u["gebuehr_cent"] = -(x["betrag_cent"] - x["gebuehr_cent"])
                u["betrag_cent"] = 0
            out.append(u)
    return sorted(out, key=lambda u: (u["datum"], u["id"]))

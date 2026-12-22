#!/usr/bin/env python3
"""Steuerberater-Autopilot: Buchungsvorschläge erstellen und freigeben. Gebucht wird nichts.

  vorschlag JJJJ-MM                  Vorschläge rechnen, schreibt JJJJ-MM/buchungen.json und buchungen.csv
  freigeben JJJJ-MM --klare          alle mit Status klar
  freigeben JJJJ-MM --alle           auch prüfen und Sonderfälle, erst nachdem der Mensch sie gesehen hat
  freigeben JJJJ-MM ID [ID ...]      einzelne Vorgänge
  zuruecknehmen ID [ID ...]          Freigabe zurücknehmen
  regel NAME KATEGORIE [KONTO]       bestätigte Regel für einen Anbieter, KONTO nur bei Abweichung der Kanzlei
  regel NAME loeschen
  umsatz UMSATZ-ID KATEGORIE         Zahlung ohne Beleg einer Kategorie zuordnen (z. B. bankgebuehr)
  personenkonto NAME NUMMER          Nummer der Kanzlei für einen Kunden oder Lieferanten
  lernen                             Regeln vorschlagen, wo dieselbe Zuordnung schon zweimal freigegeben wurde
  lernen DATEI.csv                   Buchungsstapel der Kanzlei (DATEV-Export) mit unserem vergleichen, Regeln vorschlagen
  umsatzgrenze                       Kleinunternehmer: Einnahmen im Jahr und Abstand zur Grenze
  kurs JJJJ-MM WÄHRUNG KURS          Umsatzsteuer-Umrechnungskurs des BMF, 1 EUR = KURS, z. B. kurs 2027-01 USD 1,1673
  kategorien                         alle Kategorien mit Konten
  reise --beginn "2027-01-19 08:00" --ende "2027-01-20 18:00" --ziel ORT --zweck TEXT --person NAME
        [--fruehstueck N] [--mittag N] [--abend N] [--km N]
                                     Eigenbeleg für Pauschalen (nur Inland) erzeugen und ablegen
"""
import csv
import hashlib
import json
import re
import sys
from datetime import date, datetime, timedelta

import abgleich as ab
import anbieterexport as ax
import belege as bl
import gemeinsam as g
import verkaeufe as vk


def daten(name):
    return json.loads((g.HIER.parent / "daten" / name).read_text(encoding="utf-8"))


KATEGORIEN = daten("kategorien.json")
WERTE = daten("steuerwerte.json")
RECHTSFORM = r"\b(gmbh|ug|ag|kg|ohg|gbr|mbh|inc|llc|ltd|limited|haftungsbeschränkt|se|bv|sarl)\b"


def schluessel(name, liste):
    a = g.anbieter_von(name, liste)
    if a:
        return a["name"].lower()
    t = re.sub(RECHTSFORM, " ", re.sub(r"[^a-zäöüß0-9& ]+", " ", name.lower().replace(".", "")))
    return re.sub(r"\s+", " ", t).strip() or name.lower().strip()


class Lauf:
    def __init__(self, w):
        self.w, self.e, self.liste = w, g.einstellungen(w), g.anbieter()
        if self.e["skr"] not in ("03", "04"):
            g.ende("skr muss 03 oder 04 sein.")
        if self.e["rechtsform"] not in ("einzel", "kapital") or self.e["buchungsweise"] not in ("zahlung", "rechnung"):
            g.ende("rechtsform ist einzel oder kapital, buchungsweise ist zahlung oder rechnung.")
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", self.e["startmonat"]):
            g.ende("startmonat fehlt (belege.py einrichten PFAD startmonat=JJJJ-MM). Ab da wird gebucht.")
        if not 4 <= self.e["sachkontenlaenge"] <= 8:
            g.ende("sachkontenlaenge liegt zwischen 4 und 8.")
        self.skr = "skr" + self.e["skr"]
        self.fest = {k: self.konto(v) for k, v in KATEGORIEN["feste_konten"][self.skr].items()}
        self.belege = g.laden(w / "belege.json", [])
        self.nach_id = {b["id"]: b for b in self.belege}
        self.regeln = g.laden(w / "regeln.json", {})
        self.personen = g.laden(w / "personenkonten.json", {})
        self.entscheid = g.laden(w / "entscheidungen.json", {})
        self.ums, _ = ab.umsaetze(w)
        self.erg, _ = ab.abgleichen(self.ums, self.belege, self.entscheid, self.liste, ab.gesperrt(w))
        self.gebuehrenbeleg = ab.gebuehrenrechnungen(self.ums, self.belege)
        self.kurse = g.laden(w / "kurse.json", {})
        self.ums = [self.in_euro(u) for u in self.ums]
        self.verkaeufe = vk.Verkaeufe(w, self.e, self.ums)
        self.gebuehrensteuer = self.verkaeufe._paare("gebuehrensteuer", list(ax.NAMEN), ("0", "19", "rc-eu", "rc-drittland"))
        self.zahlung = {}                      # Beleg-ID -> Umsatz
        for u in self.ums:
            for bid in self.erg[u["id"]]["belege"]:
                self.zahlung[bid] = u
        self.bank = {}
        for x in self.e["bankkonten"]:
            o, _, k = x.partition("=")
            if not re.fullmatch(r"\d+", k):
                g.ende("bankkonten als ORDNER=KONTO angeben, z. B. giro=1800")
            self.bank[o] = self.konto(k)

    # ---------------------------------------------------- Kleinunternehmer

    def klein(self):
        """Einnahmen nach Zahlungseingang je Jahr und die Zahlungen, ab denen die Grenze überschritten ist."""
        def euro(n):
            c = g.cent(self.e[n]) if self.e[n] else None
            return c if c is not None or not self.e[n] else g.ende(f"{n} ist kein Betrag.")
        vor, start = euro("vorjahresumsatz"), euro("umsatz_vor_start")
        j0, grenzen = self.e["startmonat"][:4], WERTE["kleinunternehmer"]
        jahre, ueber, ungezaehlt = {j0: start or 0}, {}, {}
        for u in sorted(self.ums, key=lambda u: (u["datum"], u["id"])):
            j, e = u["datum"][:4], self.erg[u["id"]]
            if u["datum"][:7] < self.e["startmonat"]:
                continue
            aus = [i for i in e["belege"] if i in self.nach_id and self.nach_id[i]["art"] == "ausgang"]
            if u.get("typ") in ("verkauf", "erstattung") or aus:
                if u["waehrung"] != "EUR":
                    ungezaehlt.setdefault(j, []).append(u)
                    continue
                jahre[j] = jahre.get(j, 0) + u["betrag_cent"]
                if j not in ueber and jahre[j] > self.grenze(j):
                    ueber[j] = (u["datum"], u["id"])
            elif e["status"] == "fehlt" and u["betrag_cent"] > 0:
                ungezaehlt.setdefault(j, []).append(u)
        vorjahr = lambda j: jahre[str(int(j) - 1)] if str(int(j) - 1) in jahre else vor if j == j0 else None
        return jahre, ueber, ungezaehlt, vorjahr, grenzen["vorjahr_cent"]

    def grenze(self, j):
        w = WERTE["kleinunternehmer"]
        return w["vorjahr_cent"] if j == self.e["gruendungsjahr"] else w["laufend_cent"]

    def klein_vorbei(self, d, uid=""):
        """Grund, warum für eine Einnahme an diesem Tag die Regelung nicht mehr gilt, sonst leer."""
        if not hasattr(self, "_klein"):
            self._klein = self.klein()
        _, ueber, _, vorjahr, g25 = self._klein
        j = d[:4]
        if j != self.e["gruendungsjahr"] and (vorjahr(j) or 0) > g25:
            return f"Vorjahr über {g.eur(g25)}: {j} gilt die Kleinunternehmerregelung nicht mehr. Kanzlei fragen, Einstellung kleinunternehmer ändern"
        if j in ueber and ((d, uid) >= ueber[j] if uid else d >= ueber[j][0]):
            return f"Grenze von {g.eur(self.grenze(j))} am {g.tag(g.datum(ueber[j][0]))} überschritten: Ab dieser Einnahme fällt Umsatzsteuer an, Kanzlei fragen"
        return ""

    def klein_konto(self, d):
        return self.fest["kleinunternehmer" if d >= "2026" else "kleinunternehmer_bis_2025"]

    def klein_stand(self, j):
        jahre, ueber, ungezaehlt, vorjahr, g25 = self.klein()
        c, gr, h = jahre.get(j, 0), self.grenze(j), []
        if j != self.e["gruendungsjahr"] and vorjahr(j) is None:
            h.append(f"Einnahmen {int(j) - 1} unbekannt. Bitte angeben (Einstellung vorjahresumsatz), ab {g.eur(g25)} gilt die Regelung nicht")
        if j == self.e["startmonat"][:4] and self.e["startmonat"][5:] != "01" and not self.e["umsatz_vor_start"]:
            h.append(f"Einnahmen von Januar bis zum Startmonat {self.e['startmonat']} fehlen (Einstellung umsatz_vor_start)")
        vorbei = self.klein_vorbei(j + "-12-31")
        if vorbei:
            h.append(vorbei)
        elif c > gr * 0.8:
            h.append(f"{g.eur(gr - c)} bis zur Grenze. Vor der nächsten größeren Rechnung mit der Kanzlei sprechen")
        if not vorbei and c > g25:
            h.append(f"Über {g.eur(g25)}: Ab 1. Januar {int(j) + 1} musst du Umsatzsteuer berechnen")
        elif not vorbei and gr != g25 and c > g25 * 0.8:
            h.append(f"{g.eur(g25 - c)} bis {g.eur(g25)}. Darüber gilt die Regelung ab {int(j) + 1} nicht mehr")
        if ungezaehlt.get(j):
            h.append(f"{len(ungezaehlt[j])} Zahlungseingänge ohne Zuordnung oder ohne Eurobetrag sind nicht mitgezählt")
        return {"jahr": j, "einnahmen": g.eur(c), "grenze": g.eur(gr), "hinweise": h}

    def in_euro(self, u):
        """Bewegungen auf Fremdwährungsguthaben beim Anbieter zum Monatskurs in Euro. Ohne Kurs bleibt alles, wie es ist."""
        k = self.kurse.get(u["datum"][:7], {}).get(u["waehrung"])
        if "typ" not in u or u["waehrung"] == "EUR" or not k:
            return u
        return {**u, "betrag_cent": round(u["betrag_cent"] / k), "gebuehr_cent": round(u["gebuehr_cent"] / k), "waehrung": "EUR",
                "original": [u["betrag_cent"], u["waehrung"], u["gebuehr_cent"], k]}

    def kurs_fehlt(self, wg, m):
        return f"Umrechnungskurs {wg} für {m} fehlt (kontierung.py kurs {m} {wg} …, Quelle: BMF)"

    def konto(self, k):
        """Sachkonto auf die Länge der Kanzlei bringen: 1800 -> 180000 bei Länge 6."""
        return k if len(k) >= self.e["sachkontenlaenge"] else k.ljust(self.e["sachkontenlaenge"], "0")

    def bankkonto(self, u):
        if u["konto"] in self.bank:
            return self.bank[u["konto"]]
        if "typ" in u:
            return self.fest[u["konto"]]
        konten = {x["konto"] for x in self.ums if "typ" not in x}
        return self.fest["bank"] if len(konten) == 1 else ""

    def person(self, name, art):
        k = f"{art}:{schluessel(name, self.liste)}"
        if k not in self.personen:
            f = 10 ** (self.e["sachkontenlaenge"] - 4)
            start = (10000 if art == "kunde" else 70000) * f
            belegt = {int(p["konto"]) for p in self.personen.values()}
            n = start + 1
            while n in belegt:
                n += 1
            self.personen[k] = {"konto": str(n), "name": name}
        return self.personen[k]["konto"]

    def ist_auslage(self, u):
        return u["betrag_cent"] < 0 and any(k.lower() in u["name"].lower() for k in self.e["auslagen_an"])

    # ---------------------------------------------------- Beleg -> Buchungszeilen

    def euro(self, b):
        """Bruttobetrag in Euro-Cent. Fremdwährung: der Betrag, der wirklich abgebucht wurde."""
        if b["waehrung"] == "EUR":
            return b["brutto_cent"]
        u = self.zahlung.get(b["id"])
        if not u or u["waehrung"] != "EUR" or len(self.erg[u["id"]]["belege"]) != 1:
            return None
        return abs(u["betrag_cent"]) * (1 if b["brutto_cent"] > 0 else -1)

    def beleg_zeilen(self, b, gesamt, v):
        """Aufteilung auf Sachkonten: [(Cent, Gegenkonto, BU, Sachverhalt, USt-ID)]. Lücken stehen in v['fehlt']."""
        steuer = b.get("steuer")
        if not steuer:
            v["fehlt"].append("Steuersatz vom Beleg erfassen (belege.py angaben --steuer)")
            return []
        # Teilbeträge auf den Euro-Gesamtbetrag bringen (Fremdwährung, Skonto), Rest auf den größten Teil
        teile = [[s, round(c * gesamt / b["brutto_cent"])] for s, c in steuer]
        teile[max(range(len(teile)), key=lambda i: abs(teile[i][1]))][1] += gesamt - sum(c for _, c in teile)
        return self._ausgang(b, teile, v) if b["art"] == "ausgang" else self._eingang(b, teile, v)

    def _ausgang(self, b, teile, v):
        if self.e["kleinunternehmer"]:
            u = self.zahlung.get(b["id"])
            saetze = {s for s, _ in teile}
            vorbei = self.klein_vorbei(u["datum"], u["id"]) if u else self.klein_vorbei(b["datum"])
            if saetze & {"19", "7"}:
                v["fehlt"].append("Auf deiner Rechnung steht Umsatzsteuer, du bist aber Kleinunternehmer. Die Steuer schuldest du, solange die Rechnung "
                                  "nicht berichtigt ist. Kanzlei fragen")
            elif saetze != {"0"}:
                v["fehlt"].append("Kleinunternehmer mit Kunden im Ausland: eigene Regeln, Kanzlei fragen")
            elif vorbei:
                v["fehlt"].append(vorbei)
            return [] if v["fehlt"] else [(c, self.klein_konto(b["datum"]), "", "", "") for _, c in teile]
        out = []
        for s, c in teile:
            k = {"19": "erloes_19", "7": "erloes_7", "rc-eu": "erloes_eu", "rc-drittland": "erloes_drittland",
                 "ig-lieferung": "ig_lieferung", "ausfuhr": "ausfuhr"}.get(s)
            if not k:
                v["fehlt"].append("Rechnung ohne Umsatzsteuer: Grund klären (Ausland oder steuerfrei?)")
                return []
            if s in ("rc-eu", "ig-lieferung") and not b.get("ustid"):
                v["fehlt"].append("USt-ID des EU-Kunden fehlt (belege.py angaben --ustid)")
            if s == "ausfuhr":
                v["sonder"].append("Ausfuhr nur steuerfrei mit Ausfuhrnachweis")
            elif s == "ig-lieferung":
                v["sonder"].append("Warenlieferung an EU-Firma: Zusammenfassende Meldung und Gelangensbestätigung nötig")
            elif s.startswith("rc"):
                v["sonder"].append("Auslandskunde, keine deutsche USt" + (", Zusammenfassende Meldung nötig" if s == "rc-eu" else ""))
            out.append((c, self.fest[k], "", "", b.get("ustid", "") if s in ("rc-eu", "ig-lieferung") else ""))
        return out

    def _eingang(self, b, teile, v):
        if any(s in ("ig-lieferung", "ausfuhr") for s, _ in teile):
            v["fehlt"].append("ig-lieferung und ausfuhr gibt es nur für eigene Rechnungen. Wareneinkauf im Ausland: Kanzlei fragen")
            return []
        r = self.regeln.get(schluessel(b["lieferant"], self.liste))
        a = g.anbieter_von(b["lieferant"], self.liste)
        kat = b.get("kategorie") or (r or {}).get("kategorie") or (a or {}).get("kategorie")
        if not kat:
            v["fehlt"].append("Wofür war das? Kategorie fehlt")
            return []
        k = KATEGORIEN["kategorien"][kat]
        v["kategorie"] = kat
        konto = k[self.skr]
        if self.e["rechtsform"] == "einzel" and "einzel" in k:
            konto = k["einzel"][self.skr]
        if r and r["kategorie"] == kat:
            konto = r.get("konto") or konto
            art = "+".join(sorted({s for s, _ in teile}))
            if r.get("steuer") and r["steuer"] != art:
                v["pruefen"].append(f"Steuer anders als sonst ({r['steuer']}, jetzt {art})")
        elif not b.get("kategorie"):
            v["pruefen"].append(f"neuer Anbieter, Vorschlag: {k['name']}")
        elif not k.get("sonderfall"):
            v["pruefen"].append(f"noch keine bestätigte Regel: {k['name']}")
        if b["waehrung"] != "EUR":
            v["sonder"].append(f"Fremdwährung {g.eur(b['brutto_cent'], b['waehrung'])}, gebucht mit dem Bankbetrag")
        netto = sum(c / (1 + int(s) / 100) if s in ("19", "7") else c for s, c in teile)
        if kat == "anschaffung":
            if abs(netto) > WERTE["gwg_netto_cent"]:
                konto = k["anlage"][self.skr]
                v["sonder"].append(f"Anlage über {g.eur(WERTE['gwg_netto_cent'])} netto: Konto und Abschreibung bestimmt die Kanzlei")
            else:
                v["sonder"].append("Sofortabzug vorgeschlagen, die Kanzlei kann auch einen Sammelposten bilden")
        elif kat in ("buero", "sonstiges", "wartung") and abs(netto) > WERTE["gwg_netto_cent"]:
            v["pruefen"].append("hoher Betrag, vielleicht eine Anschaffung?")
        if kat.startswith("reise"):
            v["sonder"].append("Reisekosten" + ("" if b["notiz"] else ": Zweck der Reise fehlt"))
        out = []
        for s, c in teile:
            bu = sach = ""
            if s in ("19", "7") and not self.e["kleinunternehmer"]:
                bu = {"19": "9", "7": "8"}[s]
            elif s.startswith("rc"):
                bu = "95" if self.e["kleinunternehmer"] else "94"
                sach = "7" if s == "rc-eu" else "1"
                v["sonder"].append("Reverse Charge (§ 13b), Anbieter aus " + ("der EU" if s == "rc-eu" else "einem Drittland")
                                   + (". Auch Kleinunternehmer müssen diese Steuer anmelden" if self.e["kleinunternehmer"] else ""))
            if kat == "bewirtung":
                ab_teil = round(c * WERTE["bewirtung_abziehbar_prozent"] / 100)
                out += [(ab_teil, self.konto(konto), bu, sach, ""),
                        (c - ab_teil, self.konto(k["nicht_abziehbar"][self.skr]), bu, sach, "")]
            else:
                out.append((c, self.konto(konto), bu, sach, ""))
        if kat == "bewirtung":
            n = b["notiz"].lower()
            if "anlass" not in n or "teilnehmer" not in n:
                v["fehlt"].append("Bewirtung: Anlass und Teilnehmer fehlen")
            elif "vorschlag" in n:
                v["fehlt"].append("Bewirtung: Anlass und Teilnehmer noch nicht bestätigt")
            v["sonder"].append(f"Bewirtung, {WERTE['bewirtung_abziehbar_prozent']} % abziehbar")
        return out

    # ---------------------------------------------------- Vorgänge

    def neu(self, vid, art, d, wer, **x):
        return dict(id=vid, art=art, datum=d, wer=wer, zeilen=[], fehlt=[], pruefen=[], sonder=[], kategorie="", betrag=0, **x)

    def zeile(self, cent, konto, gegenkonto, haben_wenn_positiv, d, feld1, text, bu="", sach="", ustid="", beleg="", eu_satz=""):
        """cent > 0 heißt: konto steht im Haben, wenn haben_wenn_positiv, sonst im Soll. Negativ dreht die Seite."""
        h = haben_wenn_positiv == (cent > 0)
        return dict(cent=abs(cent), sh="H" if h else "S", konto=konto, gegenkonto=gegenkonto, bu=bu, sachverhalt=sach,
                    ustid=ustid, datum=d, belegfeld1=feld1, text=text, beleg=beleg, **({"eu_satz": eu_satz} if eu_satz else {}))

    def feld1(self, b):
        t = b["nummer"] or b["id"]
        for x, y in zip("äöüÄÖÜß", ("ae", "oe", "ue", "Ae", "Oe", "Ue", "ss")):
            t = t.replace(x, y)
        return re.sub(r"[^A-Za-z0-9$&%*+/-]", "-", t)[:36]

    def rechnung(self, b):
        v = self.neu("R" + b["id"][1:], "Rechnung" if b["art"] == "ausgang" else "Beleg", b["datum"], b["lieferant"], belege=[b["id"]])
        gesamt = self.euro(b)
        v["betrag"] = abs(gesamt or 0)
        if gesamt is None:
            v["fehlt"].append(f"Eurobetrag unbekannt ({g.eur(b['brutto_cent'], b['waehrung'])}), Zahlung noch nicht gefunden")
            return v
        aus = b["art"] == "ausgang"
        u = self.zahlung.get(b["id"])
        p = self.person(b["lieferant"], "kunde" if aus else "lieferant")
        zeilen = self.beleg_zeilen(b, gesamt, v)
        zeilen += self.trinkgeld(b, u, v)
        v["zeilen"] = [self.zeile(c, p, k, not aus, b["datum"], self.feld1(b), b["lieferant"], bu, s, i, b["datei"])
                       for c, k, bu, s, i in zeilen if c]
        return v

    def trinkgeld(self, b, u, v):
        if v["kategorie"] != "bewirtung" or not u or b["waehrung"] != u["waehrung"] or len(self.erg[u["id"]]["belege"]) != 1:
            return []
        mehr = abs(u["betrag_cent"]) - abs(b["brutto_cent"])
        if mehr <= 0:
            return []
        v["sonder"].append(f"Trinkgeld {g.eur(mehr)}, muss auf dem Beleg stehen")
        k = KATEGORIEN["kategorien"]["bewirtung"]
        a = round(mehr * WERTE["bewirtung_abziehbar_prozent"] / 100)
        return [(a, self.konto(k[self.skr]), "", "", ""), (mehr - a, self.konto(k["nicht_abziehbar"][self.skr]), "", "", "")]

    def geld(self, u):
        e = self.erg[u["id"]]
        v = self.neu("Z" + u["id"][1:], "Zahlung", u["datum"], u["name"] or u["zweck"][:40], umsatz=u["id"], belege=e["belege"])
        if "typ" in u:
            v["art"] = "Zahlungsanbieter"
        cent = e.get("betrag_cent", u["betrag_cent"])      # Auszahlung: der Betrag vom Bankkonto zählt
        v["betrag"] = abs(cent)
        if e.get("abweichung"):
            v["pruefen"].append(e["grund"])
        bank = self.bankkonto(u)
        if not bank:
            v["fehlt"].append(f"Sachkonto für {u['konto']} fehlt (Einstellung bankkonten)")
        if u.get("typ") == "klaeren":
            v["fehlt"].append(f"Bei {ax.NAMEN[u['konto']]} nachsehen, was das ist")
            return v
        if "typ" in u and u["waehrung"] != "EUR":
            v["fehlt"].append(self.kurs_fehlt(u["waehrung"], u["datum"][:7]))
            return v
        if u.get("original"):
            v["sonder"].append(f"{g.eur(abs(u['original'][0]), u['original'][1])}, umgerechnet zum Monatskurs {str(u['original'][3]).replace('.', ',')}")
        if u["waehrung"] != "EUR":
            v["fehlt"].append("Konto in Fremdwährung: mit der Kanzlei klären")
            return v
        zahl = lambda c, k, f, t, **x: self.zeile(c, bank, k, True, u["datum"], f, t, **x)   # c > 0: Geld geht raus
        raus = -cent
        if e["status"] == "umbuchung":
            v["zeilen"] = [zahl(raus, self.fest["geldtransit"], "", "Umbuchung")]
            return v
        if e["status"] == "privat":
            if self.e["rechtsform"] == "einzel":
                v["zeilen"] = [zahl(raus, self.fest["privat"], "", "Privat")]
            else:
                v["fehlt"].append("Private Zahlung vom Firmenkonto einer GmbH/UG: Kanzlei fragen, nicht selbst buchen")
            return v
        if not e["belege"]:
            kat = self.entscheid.get(u["id"], {}).get("kategorie")
            if not kat:
                t = f"{u['name']} {u['zweck']}".lower()
                if re.search(r"finanzamt|steuerkasse", t):
                    kat = "ust-vorauszahlung" if re.search(r"\bust\b|umsatzsteuer|\bustva\b", t) else \
                        "koerperschaftsteuer" if re.search(r"\bkst\b|körperschaft", t) else \
                        "gewerbesteuer" if re.search(r"\bgewst\b|gewerbesteuer", t) else None
                    if kat == "koerperschaftsteuer":
                        v["pruefen"].append("Solidaritätszuschlag enthalten? Dann aufteilen")
                elif re.search(r"entgeltabschluss|kontoführung|bankentgelt", t):
                    kat = "bankgebuehr"
                if kat:
                    v["pruefen"].append("ohne Beleg, aus dem Verwendungszweck erkannt")
            if not kat:
                v["fehlt"].append("Beleg fehlt" if e["status"] == "fehlt" else "ohne Beleg: Wofür war das? Kategorie fehlt")
                return v
            v["kategorie"] = kat
            v["zeilen"] = [zahl(raus, self.konto(KATEGORIEN["kategorien"][kat][self.skr]), "", v["wer"])]
            return v
        if e["status"] == "pruefen":
            v["pruefen"].append(e["grund"])
        belege = [self.nach_id[i] for i in e["belege"] if i in self.nach_id]
        summe = sum((1 if b["art"] == "eingang" else -1) * (self.euro(b) or 0) for b in belege)
        if len(belege) != 1 and summe != raus:
            v["fehlt"].append("Summe der Belege passt nicht zur Zahlung")
            return v
        for b in belege:
            vz = 1 if b["art"] == "eingang" else -1
            teil = raus if len(belege) == 1 else vz * self.euro(b)
            if self.direkt(b):
                zeilen = self.beleg_zeilen(b, vz * teil - self.mehrbetrag(b, u), v)
                zeilen += self.trinkgeld(b, u, v)
                v["zeilen"] += [zahl(vz * c, k, self.feld1(b), b["lieferant"], bu=bu, sach=s, ustid=i, beleg=b["datei"])
                                for c, k, bu, s, i in zeilen if c]
                if self.ist_auslage(u):
                    v["sonder"].append(f"Auslage, erstattet an {u['name']}")
            else:
                p = self.person(b["lieferant"], "lieferant" if vz == 1 else "kunde")
                v["zeilen"].append(zahl(teil, p, self.feld1(b), b["lieferant"], beleg=b["datei"]))
                if b["datum"][:7] < self.e["startmonat"]:
                    v["sonder"].append("Rechnung liegt vor dem Startmonat, müsste schon gebucht sein")
        return v

    def mehrbetrag(self, b, u):
        """Mehrbetrag bei Bewirtung, damit er nicht auf die Steuersätze verteilt wird."""
        r = self.regeln.get(schluessel(b["lieferant"], self.liste)) or {}
        if (b.get("kategorie") or r.get("kategorie")) != "bewirtung" or b["waehrung"] != "EUR":
            return 0
        return max(0, abs(u["betrag_cent"]) - abs(b["brutto_cent"])) if len(self.erg[u["id"]]["belege"]) == 1 else 0

    def direkt(self, b):
        """Ohne Umweg über ein Personenkonto: bei EÜR immer, sonst nur erstattete Auslagen."""
        u = self.zahlung.get(b["id"])
        return self.e["buchungsweise"] == "zahlung" or (u is not None and self.ist_auslage(u))

    def bu(self, s):
        """(BU-Schlüssel, Sachverhalt) für einen Eingangsumsatz."""
        if s.startswith("rc"):
            return ("95" if self.e["kleinunternehmer"] else "94"), ("7" if s == "rc-eu" else "1")
        return ("" if self.e["kleinunternehmer"] else {"19": "9", "7": "8"}.get(s, "")), ""

    def tausch(self, u):
        """Guthaben beim Anbieter in Euro getauscht: Nur der Unterschied zum Monatskurs wird gebucht."""
        c, wg = u["fremd"]
        v = self.neu("Z" + u["id"][1:], "Zahlungsanbieter", u["datum"], f"{ax.NAMEN[u['konto']]} Währungstausch", umsatz=u["id"], belege=[])
        k = self.kurse.get(u["datum"][:7], {}).get(wg)
        if not k:
            v["fehlt"].append(self.kurs_fehlt(wg, u["datum"][:7]))
            return v
        diff = u["betrag_cent"] + round(c / k)         # Euro rein, Fremdwährung zum Monatskurs raus (oder umgekehrt)
        v["betrag"] = abs(diff)
        v["sonder"].append(f"{g.eur(abs(c), wg)} gegen {g.eur(abs(u['betrag_cent']))} getauscht, gebucht wird die Kursdifferenz")
        if not diff:
            v["fehlt"].append("keine Kursdifferenz, nichts zu buchen")
            return v
        v["zeilen"] = [self.zeile(-diff, self.bankkonto(u), self.fest["kursgewinn" if diff > 0 else "kursverlust"], True, u["datum"],
                                  f"{u['konto'].upper()}-{u['datum'][:7]}-K", v["wer"])]
        return v

    def sammel(self, m, exporte):
        """Verkäufe, Erstattungen und Gebühren je Anbieter und Monat als Sammelbuchung mit Einzelaufstellung."""
        gruppen, weg = {}, [(vid, set(ids)) for x in exporte for vid, ids in x.get("sammel", {}).items()]
        verkauft = {i.split(":")[1] for _, ids in weg for i in ids if not i.startswith("gebuehr")}
        for u in self.ums:
            if u.get("typ") is None or u["datum"][:7] != m:
                continue
            wg = (u.get("original") or ["", u["waehrung"]])[1]
            if u["typ"] in ("verkauf", "erstattung") and self.erg[u["id"]]["status"] == "sammel":
                for c, f in self.verkaeufe.faelle(u, m):
                    vorbei = self.klein_vorbei(u["datum"], u["id"]) if f["konto"] == "kleinunternehmer" else ""
                    if vorbei:
                        f["schluessel"], f["titel"] = f["schluessel"] + "-ueber", " über der Grenze"
                        f["fehlt"].append(vorbei)
                    art = f"{u['typ']}/{f['schluessel']}"
                    # Einmal übergeben bleibt übergeben, auch wenn eine Einstellung den Steuerfall jetzt ändert
                    if u["id"] in verkauft and not any(f"{art}:{u['id']}" in ids for _, ids in weg):
                        continue
                    gruppen.setdefault((u["konto"], art, wg), ([], f))[0].append((c, u))
            if u["gebuehr_cent"]:
                gruppen.setdefault((u["konto"], "gebuehr", wg), ([], None))[0].append((-u["gebuehr_cent"], u))
        out = []
        for (a, art, wg), (us, f) in sorted(gruppen.items(), key=lambda x: x[0]):
            # Schon Übergebenes bleibt eine eigene Gruppe, nur der Rest wird neu vorgeschlagen
            teile, rest = [], us
            for vid, ids in weg:
                x = [t for t in rest if f"{art}:{t[1]['id']}" in ids]
                if x:
                    teile.append((vid, x))
                    rest = [t for t in rest if t not in x]
            if rest:
                h = hashlib.sha256("|".join([a, art, wg, *sorted(t[1]["id"] for t in rest)]).encode()).hexdigest()[:10]
                teile.append(("S-" + h, rest))
            out += [self.sammelbuchung(vid, a, art, wg, x, f, m) for vid, x in teile]
        return out

    def sammelbuchung(self, vid, a, art, wg, teile, fall, m):
        geb, us = fall is None, [u for _, u in teile]
        cent = sum(c for c, _ in teile)
        titel = {"verkauf": "Verkäufe", "erstattung": "Erstattungen", "gebuehr": "Gebühren"}[art.split("/")[0]]
        titel += (fall["titel"] if fall else "") + ("" if wg == "EUR" else f" ({wg})")
        v = self.neu(vid, "Sammelbuchung", max(u["datum"] for u in us), f"{ax.NAMEN[a]} {titel}", belege=[],
                     sammel=sorted(f"{art}:{u['id']}" for u in us))
        v["betrag"] = abs(cent)
        v["sonder"].append(f"{len(us)} Zahlungen zusammengefasst, Aufstellung liegt bei")
        if us[0]["waehrung"] != "EUR":
            v["fehlt"].append(self.kurs_fehlt(wg, m))
        elif wg != "EUR":
            v["sonder"].append(f"{wg} zum Monatskurs {str(us[0]['original'][3]).replace('.', ',')} umgerechnet")
        if art.startswith("erstattung") and any(re.search(r"dispute|chargeback|rückbuchung", u["zweck"], re.I) for u in us):
            v["pruefen"].append("enthält Rückbuchungen (Streitfälle)")
        if fall:
            for x in ("fehlt", "pruefen", "sonder"):
                v[x] += fall[x]
        s = self.gebuehrensteuer.get(a)
        if geb and s is None:
            v["fehlt"].append(f"Steuer auf Gebühren von {ax.NAMEN[a]} festlegen (Einstellung gebuehrensteuer)")
        datei = self.w / m / "zahlungsanbieter" / f"{m}_{a}_{art.split('/')[0]}_{vid[2:]}.csv"
        datei.parent.mkdir(parents=True, exist_ok=True)
        with open(datei, "w", encoding="utf-8-sig", newline="") as f:
            c = csv.writer(f, delimiter=";")
            c.writerow(["Datum", "Nummer beim Anbieter", "Betrag EUR", "Originalbetrag", "Währung", "Land"])
            for x, u in sorted(teile, key=lambda t: (t[1]["datum"], t[1]["id"])):
                orig = u["original"][2 if geb else 0] if u.get("original") else u["gebuehr_cent" if geb else "betrag_cent"]
                c.writerow([g.tag(g.datum(u["datum"])), u["nr"], g.eur(x).replace(" €", "") if u["waehrung"] == "EUR" else "",
                            g.eur(orig).replace(" €", ""), wg, "" if geb else self.verkaeufe.teile(u)[1]])
        beleg = datei.relative_to(self.w).as_posix()
        if geb:
            v["kategorie"] = "bankgebuehr"
            r = next((b for b, x in self.gebuehrenbeleg.items() if x == (a, m)), None)
            if r:
                v["belege"], beleg = [r], self.nach_id[r]["datei"]
                p = self.nach_id[r].get("steuer")
                if s and p and [x for x, _ in p] != [s]:
                    v["pruefen"].append("Steuer auf der Gebührenrechnung weicht von der Einstellung ab")
            else:
                v["pruefen"].append(f"Gebührenrechnung von {ax.NAMEN[a]} fehlt oder hat einen anderen Betrag")
        if v["fehlt"] or not cent:
            if not cent:
                v["fehlt"].append("Summe ist null, nichts zu buchen")
            return v
        if geb:
            konto, (bu, sach) = self.konto(KATEGORIEN["kategorien"]["bankgebuehr"][self.skr]), self.bu(s)
            if sach:
                v["sonder"].append("Reverse Charge (§ 13b), Anbieter aus " + ("der EU" if s == "rc-eu" else "einem Drittland"))
        else:
            konto = self.klein_konto(v["datum"]) if fall["konto"] == "kleinunternehmer" else self.fest[fall["konto"]]
            bu, sach = fall["bu"], ""
        v["zeilen"] = [self.zeile(-cent, self.bankkonto(us[0]), konto, True, v["datum"], f"{a.upper()}-{m}-{art[0].upper()}", v["wer"], bu, sach,
                                  fall["land"] if fall else "", beleg, fall["satz"] if fall else "")]
        return v

    def monat(self, m):
        if m < self.e["startmonat"]:
            g.ende(f"{m} liegt vor dem Startmonat {self.e['startmonat']}.")
        exporte = g.laden(self.w / "exporte.json", [])
        fertig = {i for x in exporte for i in x["vorgaenge"]}
        out = []
        for b in self.belege:
            if self.direkt(b) or b["id"] in self.gebuehrenbeleg:
                continue
            nachzuegler = self.e["startmonat"] <= b["datum"][:7] < m and "R" + b["id"][1:] not in fertig
            if b["datum"][:7] == m or nachzuegler:
                v = self.rechnung(b)
                if b["art"] == "eingang" and any(a in b["lieferant"].lower() and any(u["konto"] == a for u in self.ums) for a in ax.NAMEN):
                    v["pruefen"].append("Gebührenrechnung? Einbehaltene Gebühren stehen schon in der Sammelbuchung")
                if nachzuegler:
                    v["pruefen"].append(f"Nachzügler aus {b['datum'][:7]}")
                out.append(v)
        out += [self.geld(u) for u in self.ums if u["datum"][:7] == m and self.erg[u["id"]]["status"] != "sammel"
                and u.get("typ") != "umrechnung"]
        out += [self.tausch(u) for u in self.ums if u.get("typ") == "umrechnung" and u["datum"][:7] == m]
        out += self.sammel(m, exporte)
        # Zahlungen, die erst nach dem Paket ihres Monats im Export auftauchten
        for alt in sorted({x["monat"] for x in exporte if self.e["startmonat"] <= x["monat"] < m}):
            for v in self.sammel(alt, exporte):
                if v["id"] not in fertig:
                    v["pruefen"].append(f"Nachzügler aus {alt}")
                    out.append(v)
        frei = g.laden(self.w / "freigaben.json", {})
        for v in out:
            v["sonder"] = list(dict.fromkeys(v["sonder"]))
            v["pruefen"] = list(dict.fromkeys(v["pruefen"]))
            v["pruefsumme"] = hashlib.sha256(json.dumps(v["zeilen"], sort_keys=True).encode()).hexdigest()[:16]
            v["status"] = "offen" if v["fehlt"] or not v["zeilen"] else "pruefen" if v["pruefen"] else "sonderfall" if v["sonder"] else "klar"
            f = frei.get(v["id"])
            v["freigegeben"] = bool(f and f["pruefsumme"] == v["pruefsumme"] and v["status"] != "offen")
            v["freigabe_verfallen"] = bool(f and not v["freigegeben"])
        g.speichern(self.w / "personenkonten.json", self.personen)
        return sorted(out, key=lambda v: (v["datum"], v["id"]))


REIHE = {"offen": 0, "pruefen": 1, "sonderfall": 2, "klar": 3}


def betrag(v):
    return sum(z["cent"] * (1 if z["sh"] == "H" else -1) for z in v["zeilen"])


def vorschlag(w, m):
    vs = Lauf(w).monat(m)
    g.speichern(w / m / "buchungen.json", vs)
    with open(w / m / "buchungen.csv", "w", encoding="utf-8-sig", newline="") as f:
        c = csv.writer(f, delimiter=";")
        c.writerow(["Status", "Freigegeben", "Datum", "Wer", "Betrag", "S/H", "Konto", "Gegenkonto", "BU", "Hinweis", "ID"])
        for v in sorted(vs, key=lambda v: (REIHE[v["status"]], v["datum"])):
            h = "; ".join(v["fehlt"] + v["pruefen"] + v["sonder"])
            for z in v["zeilen"] or [dict(cent=v["betrag"], sh="", konto="", gegenkonto="", bu="", datum=v["datum"])]:
                wer = v["wer"] if v["wer"][:1] not in "=+-@" else "'" + v["wer"]   # keine Formeln in Excel
                c.writerow([v["status"], "ja" if v["freigegeben"] else "", g.tag(g.datum(z["datum"])), wer,
                            g.eur(z["cent"]).replace(" €", ""), z["sh"], z["konto"], z["gegenkonto"], z["bu"], h, v["id"]])
    return vs


def cmd_vorschlag(args):
    if len(args) != 1 or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", args[0]):
        g.ende("Aufruf: vorschlag JJJJ-MM")
    vs = vorschlag(g.ordner(), args[0])
    z = {s: sum(v["status"] == s for v in vs) for s in REIHE}
    if g.einstellungen(g.ordner())["kleinunternehmer"]:
        print("Kleinunternehmer: " + json.dumps(Lauf(g.ordner()).klein_stand(args[0][:4]), ensure_ascii=False))
    print(json.dumps({"monat": args[0], "vorgaenge": len(vs), **z, "freigegeben": sum(v["freigegeben"] for v in vs),
                      "freigabe_verfallen": [v["id"] for v in vs if v["freigabe_verfallen"]]}, ensure_ascii=False))
    for v in sorted(vs, key=lambda v: (REIHE[v["status"]], v["datum"])):
        print(f"{v['status']:<10} {v['id']} {v['datum']} {g.eur(v['betrag']):>12} {v['wer'][:32]:<32} "
              f"{KATEGORIEN['kategorien'].get(v['kategorie'], {}).get('name', v['art'])[:30]} | {'; '.join(v['fehlt'] + v['pruefen'] + v['sonder'])}")


def cmd_umsatzgrenze(_):
    l = Lauf(g.ordner())
    if not l.e["kleinunternehmer"]:
        g.ende("Nur für Kleinunternehmer (Einstellung kleinunternehmer=ja).")
    j = max((u["datum"][:4] for u in l.ums), default=l.e["startmonat"][:4])
    print(json.dumps(l.klein_stand(max(j, l.e["startmonat"][:4])), ensure_ascii=False, indent=2))


def cmd_freigeben(args):
    frei, o = g.optionen(args, (), ("klare", "alle"))
    if not frei or (len(frei) == 1) == (not o):
        g.ende("Aufruf: freigeben JJJJ-MM --klare | --alle | ID [ID ...]")
    w = g.ordner()
    vs, alle = vorschlag(w, frei[0]), g.laden(w / "freigaben.json", {})
    fehlt = set(frei[1:]) - {v["id"] for v in vs}
    if fehlt:
        g.ende(f"Unbekannt: {', '.join(sorted(fehlt))}")
    n, offen = 0, []
    for v in vs:
        if v["id"] in frei[1:] or o.get("alle") or (o.get("klare") and v["status"] == "klar"):
            if v["status"] == "offen":
                offen.append(v["id"])
                continue
            alle[v["id"]] = {"pruefsumme": v["pruefsumme"], "am": date.today().isoformat()}
            n += 1
    g.speichern(w / "freigaben.json", alle)
    vorschlag(w, frei[0])
    print(f"{n} freigegeben." + (f" Nicht möglich, weil noch etwas fehlt: {', '.join(offen)}" if offen else ""))


def cmd_zuruecknehmen(args):
    w = g.ordner()
    alle = g.laden(w / "freigaben.json", {})
    n = sum(alle.pop(i, None) is not None for i in args)
    g.speichern(w / "freigaben.json", alle)
    print(f"{n} zurückgenommen.")


def cmd_regel(args):
    if len(args) not in (2, 3):
        g.ende("Aufruf: regel NAME KATEGORIE [KONTO] | regel NAME loeschen")
    w, liste = g.ordner(), g.anbieter()
    regeln, k = g.laden(w / "regeln.json", {}), schluessel(args[0], liste)
    if args[1] == "loeschen":
        print("Gelöscht." if regeln.pop(k, None) else "Gab es nicht.")
    else:
        if args[1] not in KATEGORIEN["kategorien"]:
            g.ende(f"Kategorie gibt es nicht. Erlaubt: {', '.join(KATEGORIEN['kategorien'])}")
        if len(args) == 3 and not re.fullmatch(r"\d{4,8}", args[2]):
            g.ende("KONTO hat 4 bis 8 Ziffern.")
        bel = [b for b in g.laden(w / "belege.json", []) if b["art"] == "eingang" and b.get("steuer") and schluessel(b["lieferant"], liste) == k]
        steuer = "+".join(sorted({s for s, _ in max(bel, key=lambda b: b["datum"])["steuer"]})) if bel else ""
        regeln[k] = {"kategorie": args[1], "konto": args[2] if len(args) == 3 else "", "steuer": steuer, "am": date.today().isoformat()}
        print(f"Regel gespeichert: {k} -> {KATEGORIEN['kategorien'][args[1]]['name']}")
    g.speichern(w / "regeln.json", regeln)


def cmd_umsatz(args):
    if len(args) != 2 or args[1] not in KATEGORIEN["kategorien"]:
        g.ende(f"Aufruf: umsatz UMSATZ-ID KATEGORIE. Kategorien: {', '.join(KATEGORIEN['kategorien'])}")
    w = g.ordner()
    if args[0] not in {u["id"] for u in ab.umsaetze(w)[0]}:
        g.ende("Kontobewegung gibt es nicht.")
    e = g.laden(w / "entscheidungen.json", {})
    e[args[0]] = {"art": "kein-beleg", "grund": "", "kategorie": args[1]}
    g.speichern(w / "entscheidungen.json", e)
    print("Gespeichert.")


def cmd_personenkonto(args):
    if len(args) != 2 or not args[1].isdigit():
        g.ende("Aufruf: personenkonto NAME NUMMER")
    w = g.ordner()
    n = g.einstellungen(w)["sachkontenlaenge"] + 1
    if len(args[1]) != n or args[1][0] == "0":
        g.ende(f"Personenkonten haben hier {n} Stellen.")
    p = g.laden(w / "personenkonten.json", {})
    k = ("kunde" if args[1][0] < "7" else "lieferant") + ":" + schluessel(args[0], g.anbieter())
    if any(x["konto"] == args[1] and y != k for y, x in p.items()):
        g.ende("Die Nummer ist schon vergeben.")
    p[k] = {"konto": args[1], "name": args[0]}
    g.speichern(w / "personenkonten.json", p)
    print(f"{k} -> {args[1]}")


def stapel_lesen(pfad):
    """Buchungen aus einem DATEV-Buchungsstapel. Spalten nach Namen, damit auch gekürzte Exporte gehen."""
    from pathlib import Path
    roh = Path(pfad).read_bytes()
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252", errors="replace")
    r = list(csv.reader(text.splitlines(), delimiter=";"))
    if len(r) < 3 or r[0][0] not in ("EXTF", "DTVF") or len(r[0]) < 15 or r[0][2] != "21":
        g.ende("Das ist kein DATEV-Buchungsstapel. Die Kanzlei kann ihn als „DATEV-Format, Buchungsstapel“ exportieren.")
    kopf = [x.strip().lower() for x in r[1]]
    sp = lambda *n: next((i for x in n for i, k in enumerate(kopf) if k.startswith(x)), None)
    s = dict(cent=sp("umsatz"), sh=sp("soll/haben"), konto=sp("konto"), gegenkonto=sp("gegenkonto"), bu=sp("bu-schlüssel", "bu-schl"),
             tag=sp("belegdatum"), feld1=sp("belegfeld 1"), gu=sp("generalumkehr"))
    if any(s[k] is None for k in ("cent", "sh", "konto", "gegenkonto", "tag", "feld1")):
        g.ende("Im Buchungsstapel fehlen Spalten.")
    out = []
    for z in r[2:]:
        x = {k: z[i].strip() if i is not None and i < len(z) else "" for k, i in s.items()}
        c = g.cent(x["cent"])
        if c and x["gu"] not in ("1", "G"):
            out.append({**x, "cent": abs(c), "bu": x["bu"].lstrip("0"), "tag": x["tag"].zfill(4), "jahr": r[0][14][:4], "monat": r[0][14][4:6]})
    return out, int(r[0][13] or 4)


def cmd_lernen(args):
    w = g.ordner()
    exporte, liste = g.laden(w / "exporte.json", []), g.anbieter()
    regeln = g.laden(w / "regeln.json", {})
    if not args:
        frei, z = g.laden(w / "freigaben.json", {}), {}
        ids = set(frei) | {i for x in exporte for i in x["vorgaenge"]}
        for p in sorted(w.glob("[0-9]*/buchungen.json")):
            for v in g.laden(p, []):
                if v["id"] in ids and v["freigegeben"] and v["kategorie"] and v["belege"] and v["art"] in ("Beleg", "Zahlung"):
                    z.setdefault(schluessel(v["wer"], liste), []).append((v["kategorie"], v["id"]))
        t = [(k, x[0][0], len(set(x))) for k, x in sorted(z.items()) if k not in regeln and len(set(x)) >= 2 and len({y[0] for y in x}) == 1]
        for k, kat, n in t:
            print(f'{n}x freigegeben: kontierung.py regel "{k}" {kat}')
        print(f"{len(t)} neue Regeln möglich. Erst nach seinem Ja speichern.")
        return
    if len(args) != 1:
        g.ende("Aufruf: lernen [DATEI.csv]")
    neu, laenge = stapel_lesen(args[0])
    if laenge != g.einstellungen(w)["sachkontenlaenge"]:
        g.ende(f"Die Kanzlei nutzt Sachkontenlänge {laenge}. Erst einstellen: sachkontenlaenge={laenge}")
    monate = {(x["jahr"], x["tag"][2:]) for x in neu}
    unsere = [b for x in exporte for b in x.get("buchungen", []) if (b["datum"][:4], b["datum"][5:7]) in monate]
    if not unsere:
        g.ende("Für diese Monate haben wir nichts übergeben.")
    gleich, fehlt, befehle, ansehen, frei = 0, [], {}, [], list(neu)
    skr = "skr" + g.einstellungen(w)["skr"]
    def passt(b, x):
        return x["cent"] == b["cent"] and x["tag"] == b["datum"][8:10] + b["datum"][5:7] and x["feld1"] == b["belegfeld1"]
    for b in unsere:
        kand = [x for x in frei if passt(b, x)]
        if not kand:
            fehlt.append(b)
            continue
        x = max(kand, key=lambda x: len({b["konto"], b["gegenkonto"]} & {x["konto"], x["gegenkonto"]}) * 2 + (x["bu"] == b["bu"]))
        frei.remove(x)
        wo, dort = f"{g.tag(g.datum(b['datum']))} {b['wer'][:32]} {g.eur(b['cent'])}", {x["konto"], x["gegenkonto"]}
        haben = b["konto"] if b["sh"] == "H" else b["gegenkonto"]
        if haben in dort and haben != (x["konto"] if x["sh"] == "H" else x["gegenkonto"]):
            ansehen.append(f"{wo}: Soll und Haben vertauscht")
            continue
        if x["bu"] != b["bu"]:
            ansehen.append(f"{wo}: Steuerschlüssel {x['bu'] or 'keiner'} statt {b['bu'] or 'keiner'}")
        if {b["konto"], b["gegenkonto"]} == dort:
            gleich += x["bu"] == b["bu"]
        elif b["konto"] in dort:
            k = next(iter(dort - {b["konto"]}))
            if b["art"] in ("Beleg", "Zahlung") and b["kategorie"] and b["kategorie"] not in ("bewirtung", "anschaffung") and len(k) == laenge:
                kat = next((n for n, y in KATEGORIEN["kategorien"].items() if y[skr].ljust(laenge, "0") == k), None)
                befehle.setdefault(b["wer"], set()).add((kat or b["kategorie"], "" if kat else k))
                if not kat:
                    ansehen.append(f"{wo}: Konto {k} statt {b['gegenkonto']}, kennt der Skill nicht")
            else:
                ansehen.append(f"{wo}: Konto {k} statt {b['gegenkonto']}")
        elif b["gegenkonto"] in dort and len(b["konto"]) > laenge:
            befehle.setdefault(b["wer"], set()).add(("personenkonto", next(iter(dort - {b["gegenkonto"]}))))
        else:
            ansehen.append(f"{wo}: Konten {x['konto']}/{x['gegenkonto']} statt {b['konto']}/{b['gegenkonto']}")
    print(f"{len(unsere)} Buchungen verglichen: {gleich} unverändert, {len(fehlt)} nicht gefunden.")
    print("\nRegeln, erst nach seinem Ja speichern:")
    for wer, x in sorted(befehle.items()):
        pers, reg = sorted(k for a, k in x if a == "personenkonto"), sorted(y for y in x if y[0] != "personenkonto")
        if len(reg) > 1 or len(pers) > 1:
            print(f"  {wer}: von der Kanzlei unterschiedlich gebucht, keine Regel")
            continue
        for a, k in reg:
            print(f'  kontierung.py regel "{wer}" {a} {k}'.rstrip())
        for k in pers:
            print(f'  kontierung.py personenkonto "{wer}" {k}')
    if not befehle:
        print("  keine")
    if ansehen:
        print("\nAnsehen oder nachfragen:")
        print("\n".join("  " + t for t in ansehen))
    if fehlt:
        print("\nNicht gefunden (anders aufgeteilt, gelöscht oder nicht exportiert):")
        print("\n".join(f"  {g.tag(g.datum(b['datum']))} {b['wer'][:32]} {g.eur(b['cent'])}" for b in fehlt))


def cmd_kurs(args):
    if len(args) != 3 or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", args[0]) or not re.fullmatch(r"[A-Z]{3}", args[1]) \
            or not re.fullmatch(r"\d+([.,]\d+)?", args[2]) or not float(args[2].replace(",", ".")):
        g.ende("Aufruf: kurs JJJJ-MM WÄHRUNG KURS, z. B. kurs 2027-01 USD 1,1673 (1 EUR = 1,1673 USD)")
    w = g.ordner()
    k = g.laden(w / "kurse.json", {})
    k.setdefault(args[0], {})[args[1]] = float(args[2].replace(",", "."))
    g.speichern(w / "kurse.json", k)
    print(f"Gespeichert: {args[0]}, 1 EUR = {args[2]} {args[1]}")


def cmd_kategorien(_):
    for k, v in KATEGORIEN["kategorien"].items():
        print(f"{k:<20} {v['name']:<50} SKR03 {v['skr03']}  SKR04 {v['skr04']}")


def pauschale(beginn, ende, f=0, m=0, a=0):
    """Verpflegungspauschale Inland in Cent und Rechenweg."""
    if ende <= beginn:
        g.ende("Ende liegt vor dem Beginn.")
    tage = (ende.date() - beginn.date()).days
    def w(d):
        x = WERTE["reise"].get(str(d.year))
        return x or g.ende(f"Pauschalen für {d.year} fehlen in daten/steuerwerte.json")
    if tage == 0:
        summe = w(beginn)["klein_cent"] if ende - beginn > timedelta(hours=8) else 0
        weg = [f"{g.tag(beginn)}: {'über' if summe else 'nicht über'} 8 Stunden, {g.eur(summe)}"]
    else:
        summe, weg = 0, []
        for i in range(tage + 1):
            d = beginn.date() + timedelta(days=i)
            c = w(d)["klein_cent" if i in (0, tage) else "ganz_cent"]
            summe += c
            weg.append(f"{g.tag(d)}: {'An-/Abreise' if i in (0, tage) else 'voller Tag'}, {g.eur(c)}")
    voll = w(beginn)["ganz_cent"]
    kuerz = min(summe, round(voll * (0.2 * f + 0.4 * (m + a))))
    if kuerz:
        weg.append(f"Kürzung für gestellte Mahlzeiten: -{g.eur(kuerz)}")
    return summe - kuerz, weg


def cmd_reise(args):
    _, o = g.optionen(args, ("beginn", "ende", "ziel", "zweck", "person", "fruehstueck", "mittag", "abend", "km"))
    for k in ("beginn", "ende", "ziel", "zweck", "person"):
        if not o.get(k):
            g.ende(f"--{k} fehlt.")
    try:
        t = [datetime.strptime(o[k], "%Y-%m-%d %H:%M") for k in ("beginn", "ende")]
        z = {k: int(o.get(k, 0)) for k in ("fruehstueck", "mittag", "abend", "km")}
    except ValueError:
        g.ende("Zeiten als JJJJ-MM-TT HH:MM, Anzahlen als ganze Zahl.")
    w = g.ordner()
    c, weg = pauschale(*t, z["fruehstueck"], z["mittag"], z["abend"])
    teile = [("reise-verpflegung", "Verpflegungspauschale", c, weg)]
    if z["km"]:
        s = WERTE["reise"][str(t[0].year)]["km_cent"]
        teile.append(("reise-fahrt", "Kilometergeld privates Auto", z["km"] * s, [f"{z['km']} km x {g.eur(s)}"]))
    for kat, titel, cent, weg in teile:
        if not cent:
            print(f"{titel}: 0 €, kein Eigenbeleg.")
            continue
        p = w / "eingang" / f"eigenbeleg_{kat}_{t[0]:%Y%m%d%H%M}.txt"
        p.write_text("\n".join(["EIGENBELEG " + titel, "", f"Person: {o['person']}", f"Ziel: {o['ziel']}", f"Zweck: {o['zweck']}",
                                f"Beginn: {t[0]:%d.%m.%Y %H:%M}", f"Ende: {t[1]:%d.%m.%Y %H:%M}", "", *weg, "", f"Summe: {g.eur(cent)}",
                                f"Stand der Sätze: {WERTE['reise'][str(t[0].year)]['stand']}", "", "Datum, Unterschrift: ____________________", ""]), encoding="utf-8")
        print(json.dumps(bl.ablegen(w, p, {"datum": t[1].strftime("%Y-%m-%d"), "lieferant": o["person"], "brutto": f"{cent / 100:.2f}",
                                           "nummer": f"{kat}-{t[0]:%y%m%d}", "notiz": f"{o['zweck']}, {o['ziel']}", "steuer": "0", "kategorie": kat}), ensure_ascii=False))


if __name__ == "__main__":
    f = globals().get("cmd_" + sys.argv[1]) if len(sys.argv) > 1 else None
    if not f:
        print(__doc__)
        sys.exit(1)
    f(sys.argv[2:])

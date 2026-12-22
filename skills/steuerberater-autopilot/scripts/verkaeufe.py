"""Land, Steuersatz und Steuerfall je Verkauf über einen Zahlungsanbieter. Kein eigener Befehl, wird von kontierung.py benutzt.

Quellen, die genaueste zuerst: Dateien in verkaeufe/ (Bestellexport von Shopify oder eigene Liste mit den Spalten
Nummer;Land;Satz und wahlweise Brutto), Einstellung produktsteuer, Einstellung verkaufssteuer.
Passt etwas nicht zusammen, bleibt der Verkauf offen. Geraten wird nicht.
"""
import json
import re

import anbieterexport as ax
import gemeinsam as g

EU = json.loads((g.HIER.parent / "daten" / "eu_steuer.json").read_text(encoding="utf-8"))
LAND = {"DEUTSCHLAND": "DE", "GERMANY": "DE", "ÖSTERREICH": "AT", "AUSTRIA": "AT", "SCHWEIZ": "CH", "SWITZERLAND": "CH", "EL": "GR", "UK": "GB"}


def satz(text):
    """'19 %', '25,5' -> '19' / '25.5'"""
    m = re.search(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%?", text or "")
    return f"{float(m[1].replace(',', '.')):g}" if m else None


def land(text):
    t = (text or "").strip().upper()
    t = LAND.get(t, t)
    return t if re.fullmatch(r"[A-Z]{2}", t) else ""


def aus_steuer(brutto, steuern):
    """Brutto je Satz aus den Steuerbeträgen. Gibt None zurück, wenn es nicht aufgeht."""
    st = {}
    for s, c in steuern:
        if c:
            st[s] = st.get(s, 0) + c
    if not st:
        return [["0", brutto]]
    if None in st or "0" in st or len(st) > 2:
        return None
    hoch = sorted(st, key=float, reverse=True)
    teile = [[hoch[0], brutto]] if len(st) == 1 else [[hoch[0], round(st[hoch[0]] * (100 + float(hoch[0])) / float(hoch[0]))]]
    if len(st) == 2:                       # der höhere Satz lässt sich genauer zurückrechnen, der Rest gehört zum niedrigeren
        teile.append([hoch[1], brutto - teile[0][1]])
    if any(c <= 0 or abs(c * float(s) / (100 + float(s)) - st[s]) > 6 for s, c in teile):
        return None
    return teile


def shopify(rows):
    out = {}
    for r in rows:
        if not r.get("name") or not r.get("total"):      # weitere Artikelzeilen derselben Bestellung
            continue
        brutto, steuern = g.cent(r["total"]), []
        for i in range(1, 6):
            c = g.cent(r.get(f"tax {i} value") or "0")
            if c:
                m = re.search(r"\d+(?:[.,]\d+)?\s*%", r.get(f"tax {i} name", ""))
                steuern.append((satz(m[0]) if m else None, c))
        summe = g.cent(r.get("taxes") or "0")
        if len(steuern) <= 1 and summe and brutto and (not steuern or steuern[0][0] is None):   # Satz fehlt im Namen
            p = summe / (brutto - summe) * 100
            nah = min((*EU["normalsatz"].values(), 19, 7), key=lambda s: abs(s - p))
            steuern = [(f"{nah:g}" if abs(nah - p) < 0.3 else None, summe)]
        x = {"teile": aus_steuer(brutto, steuern) if brutto else None, "brutto": brutto,
             "versand": land(r.get("shipping country")), "rechnung": land(r.get("billing country"))}
        for k in (r["name"], r.get("id"), r.get("payment id"), *re.split(r"\s*\+\s*", r.get("payment references", ""))):
            if k and k.strip():
                out[k.strip().lower()] = x
    return out


def eigene(rows, name):
    out = {}
    for r in rows:
        s, l = satz(r["satz"]), land(r["land"])
        if not r["nummer"] or s is None or not l:
            g.ende(f"{name}: Zeile mit Nummer {r['nummer'] or '(leer)'} braucht Nummer, Land (2 Buchstaben) und Satz.")
        x = out.setdefault(r["nummer"].lower(), {"teile": [], "brutto": None, "versand": l, "rechnung": l})
        x["teile"].append([s, g.cent(r.get("brutto") or "")])
    for k, x in out.items():
        if len(x["teile"]) > 1 and any(c is None for _, c in x["teile"]):
            g.ende(f"{name}: Nummer {k} hat mehrere Sätze, dann braucht jede Zeile Brutto.")
        x["brutto"] = sum(c for _, c in x["teile"]) if x["teile"][0][1] is not None else None
    return out


def lesen(w):
    out = {}
    for p in sorted((w / "verkaeufe").rglob("*.csv")) if (w / "verkaeufe").is_dir() else []:
        for kopf, zeilen in ax.tabelle(p, 3):
            rows, s = [dict(zip(kopf, (c.strip() for c in r))) for r in zeilen], set(kopf)
            if {"name", "taxes", "total", "financial status"} <= s:
                out.update(shopify(rows))
                break
            if {"nummer", "land", "satz"} <= s:
                out.update(eigene(rows, p.name))
                break
        else:
            g.ende(f"verkaeufe/{p.name}: unbekannter Aufbau. Bestellexport von Shopify oder Spalten Nummer;Land;Satz;Brutto.")
    return out


class Verkaeufe:
    def __init__(self, w, e, ums):
        self.e, self.info = e, lesen(w)
        self.fest = self._paare("verkaufssteuer", list(ax.NAMEN), ("19", "7", "0"))
        self.art = self._paare("verkaufsart", list(ax.NAMEN), ("ware", "digital", "dienstleistung"))
        self.produkt = self._paare("produktsteuer", None, ("19", "7"))
        if e["oss"] not in ("", "ja", "nein"):
            g.ende("oss ist ja oder nein.")
        self.nach_nr = {u["nr"]: u for u in ums if u.get("typ") == "verkauf"}
        self.nach_nr.update({u["bezug"]: u for u in ums if u.get("typ") == "verkauf" and u["konto"] == "stripe" and u.get("bezug")})
        self.eu_netto = {}
        for u in ums:                      # Schwelle nach § 3a Abs. 5, § 3c Abs. 4 UStG
            if u.get("typ") in ("verkauf", "erstattung") and u["waehrung"] == "EUR" and self.art.get(u["konto"]) != "dienstleistung":
                teile, l, _ = self.teile(u)
                if l in EU["normalsatz"]:
                    for s, c in teile:
                        m = u["datum"][:7]
                        self.eu_netto[m] = self.eu_netto.get(m, 0) + c / (1 + float(s or 0) / 100)

    def _paare(self, name, links, rechts):
        d = {}
        for x in self.e[name]:
            a, _, s = x.rpartition("=")
            if not a or (links and a not in links) or s not in rechts:
                g.ende(f"{name}: „{x}“ geht nicht. Links {', '.join(links) if links else 'ein Wort aus der Beschreibung'}, rechts {', '.join(rechts)}.")
            d[a] = s
        return d

    def bestellung(self, u):
        texte = [u["nr"], u.get("bezug", ""), *u["zweck"].split()]
        for t in texte:
            for k in (t.lower(), t.lower().strip(".,;:()")):
                if k and k in self.info:
                    return self.info[k]
        return None

    def teile(self, u):
        """([[Satz oder None, Cent]], Land, Problem)"""
        q = u
        x = self.bestellung(u)
        if not x and u["typ"] == "erstattung" and u.get("bezug") in self.nach_nr:
            q = self.nach_nr[u["bezug"]]
            x = self.bestellung(q)
        l = u["land"] or q["land"]
        c = u["betrag_cent"]
        if x:
            l = (x["rechnung"] or x["versand"]) if self.art.get(u["konto"]) == "digital" else (x["versand"] or x["rechnung"])
            if not x["teile"]:
                return [[None, c]], land(l), "Steuerbeträge der Bestellung gehen nicht auf"
            if len(x["teile"]) == 1:
                return [[x["teile"][0][0], c]], land(l), ""
            voll = abs(c) == x["brutto"] or (u["typ"] == "verkauf" and u.get("original", ["", "EUR"])[1] != "EUR")
            if not voll:
                return [[None, c]], land(l), "Teilbetrag einer Bestellung mit zwei Steuersätzen"
            t = [[s, round(b * c / x["brutto"])] for s, b in x["teile"]]
            t[0][1] += c - sum(b for _, b in t)
            return t, land(l), ""
        treffer = {s for wort, s in self.produkt.items() if wort.lower() in q["zweck"].lower()}
        if len(treffer) > 1:
            return [[None, c]], land(l), "mehrere Einträge in produktsteuer passen"
        s = treffer.pop() if treffer else self.fest.get(u["konto"])
        return [[s, c]], land(l), ""

    def faelle(self, u, m):
        """Zerlegt einen Verkauf in [(Cent, Fall)]. Ein Fall hat schluessel, titel, konto, bu, land, satz, fehlt, pruefen, sonder."""
        teile, l, problem = self.teile(u)
        aus_bestellung = bool(self.bestellung(u) or (u["typ"] == "erstattung" and u.get("bezug") in self.nach_nr
                                                     and self.bestellung(self.nach_nr[u["bezug"]])))
        return [(c, self.fall(u["konto"], s, l, problem, aus_bestellung, m)) for s, c in teile if c]

    def fall(self, a, s, l, problem, genau, m):
        n, art = ax.NAMEN[a], self.art.get(a)
        f = {"schluessel": f"{l or '-'}-{s or '-'}", "titel": "", "konto": "", "bu": "", "land": "", "satz": "", "fehlt": [], "pruefen": [], "sonder": []}
        if self.e["kleinunternehmer"]:
            if l not in ("", "DE"):
                f["titel"] = f" {l}"
                f["fehlt"].append(f"Kleinunternehmer mit Kunden im Ausland ({l}): eigene Regeln, Kanzlei fragen")
            elif problem or s not in (None, "0"):
                f["fehlt"].append("Beim Verkauf steht Umsatzsteuer, du bist aber Kleinunternehmer. Einstellung im Shop oder verkaufssteuer prüfen, "
                                  "ausgewiesene Steuer schuldest du dem Finanzamt")
            else:
                f.update(schluessel="klein" + ("" if l else "-ohneland"), konto="kleinunternehmer")
                if not l:
                    f["pruefen"].append("Land der Kunden steht nicht im Export. Nur richtig, wenn alle in Deutschland sitzen")
            return f
        if problem:
            f["fehlt"].append(problem)
            f["schluessel"] += "-unklar"
            return f

        def deutsch(zusatz=""):
            if s in ("19", "7"):
                f.update(schluessel=f"DE{zusatz}-{s}", titel=f" {s} %", konto="erloes_" + s)
            elif s is None:
                f["fehlt"].append(f"Steuersatz für Verkäufe über {n} fehlt (verkaufssteuer, produktsteuer oder Bestellexport)")
            elif s == "0":
                f["fehlt"].append("Erlöse ohne Umsatzsteuer: Grund und Konto mit der Kanzlei klären")
            else:
                f["fehlt"].append(f"{n} oder der Shop hat {s} % berechnet, erwartet wären 19 oder 7 %")
            return f
        if l in ("", "DE"):
            deutsch()
            if not l:
                f["schluessel"] += "-ohneland"
                f["pruefen"].append("Land der Kunden steht nicht im Export. Nur richtig, wenn alle in Deutschland sitzen")
            return f
        if not art:
            f["titel"] = f" {l}"
            f["fehlt"].append(f"Kunden im Ausland ({l}): Verkaufst du über {n} Waren, Digitales oder Dienstleistungen? (Einstellung verkaufsart)")
            return f
        if l in EU["normalsatz"]:
            f["titel"] = f" EU {l}"
            f["sonder"].append("EU-Kunden: gilt nur für Privatkunden. Firmen mit USt-ID als Rechnung ablegen")
            if art == "dienstleistung":
                f["pruefen"].append("Dienstleistung an EU-Privatkunden: meist deutsche Steuer, Ausnahmen klärt die Kanzlei (z. B. Veranstaltung vor Ort)")
                t = deutsch("-eu")
                t["titel"] = " EU" + t["titel"]
                return t
            if self.e["oss"] == "":
                f["fehlt"].append("Private EU-Kunden: Gilt für dich die Steuer des Ziellands (OSS)? (Einstellung oss=ja oder nein)")
                return f
            if self.e["oss"] == "nein":
                j = m[:4]
                jahr = sum(c for k, c in self.eu_netto.items() if k[:4] == j and k <= m)
                vorjahr = sum(c for k, c in self.eu_netto.items() if k[:4] == str(int(j) - 1))
                hoch = max(jahr, vorjahr)
                if hoch > EU["schwelle_netto_cent"]:
                    f["fehlt"].append(f"EU-Verkäufe {g.eur(round(hoch))} netto, über der Schwelle von {g.eur(EU['schwelle_netto_cent'])}: Kanzlei fragen, ab wann OSS gilt")
                    return f
                if hoch > EU["schwelle_netto_cent"] * 0.8:
                    f["pruefen"].append(f"EU-Verkäufe {g.eur(round(hoch))} netto, bald über der Schwelle von {g.eur(EU['schwelle_netto_cent'])}")
                t = deutsch("-eu")
                t["titel"] = " EU" + t["titel"]
                return t
            normal = f"{EU['normalsatz'][l]:g}"
            if not genau:
                if s != "19":
                    f["fehlt"].append(f"Ermäßigter Satz in {l} unbekannt: Bestellexport oder eigene Liste in verkaeufe/ ablegen")
                    return f
                ziel = normal
                f["pruefen"].append(f"Normalsatz {normal.replace('.', ',')} % für {l} angenommen, Satz steht nicht im Export")
            elif s in ("0", None) or s not in {normal, *(f"{x:g}" for x in EU["ermaessigt"].get(l, []))}:
                f["fehlt"].append(f"Der Shop hat {s or '?'} % für {l} berechnet, normal wären {normal.replace('.', ',')} %")
                return f
            else:
                ziel = s
            f.update(schluessel=f"{l}-oss-{ziel}", titel=f" OSS {l} {ziel.replace('.', ',')} %", konto="oss_" + art, bu=EU["bu"][art],
                     land="EL" if l == "GR" else l, satz=f"{float(ziel):.2f}".replace(".", ","))
            f["pruefen"].append("OSS: Konto und Steuerschlüssel beim ersten Mal von der Kanzlei bestätigen lassen")
            return f
        f["titel"] = f" Drittland {l}"
        if genau and s not in ("0", None):
            f["fehlt"].append(f"Der Shop hat {s} % Steuer für {l} berechnet. Kanzlei fragen, was damit passiert")
        elif art == "dienstleistung":
            f["fehlt"].append(f"Dienstleistung an Kunden in {l}: hängt von Art und Kunde ab, Kanzlei fragen")
        else:
            f.update(schluessel="drittland-" + art, titel=" Drittland " + ("Ausfuhr" if art == "ware" else "digital"),
                     konto="ausfuhr" if art == "ware" else "erloes_drittland")
            f["sonder"].append("Ausfuhr nur steuerfrei mit Ausfuhrnachweis" if art == "ware" else "in Deutschland nicht steuerbar")
            f["pruefen"].append("Steuer- und Registrierungspflicht im Land des Kunden prüfen (z. B. Großbritannien, Schweiz)")
        return f

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""De la récolte au fichier que lit l'app.

    python3 publier.py            # recolte.json + agenda.json de la veille -> agenda.json

- Un même spectacle annoncé par deux sources (la salle et les musées bruxellois, le KVS et le Théâtre
  National pour une coproduction jouée au même endroit) n'apparaît qu'une fois.
- Une salle qui se tait d'un coup garde ses dates de la veille pendant dix jours : un site qui change de
  forme ne doit pas vider l'agenda. Le compte rendu le dit, et la veille du lundi ouvre un ticket.
- Un relevé manifestement cassé (moins de la moitié de la veille) est refusé.
"""
import datetime as dt
import json
import math
import os
import re
import sys
import unicodedata

ICI = os.path.dirname(os.path.abspath(__file__))
f = lambda n: os.path.join(ICI, n)


def cle(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))
    return {m for m in re.findall(r"[a-z0-9]+", t) if len(m) > 2 and m not in ("les", "des", "the", "van", "het", "een", "avec", "par", "and", "pour", "une", "visite", "expo", "exposition")}


def proche(a, b):
    x, y = cle(a), cle(b)
    if not x or not y: return a.lower() == b.lower()
    return len(x & y) / min(len(x), len(y)) >= 0.7


def loin(a, b):
    return math.hypot((a["lat"] - b["lat"]) * 111200, (a["lon"] - b["lon"]) * 70300)


MULTI = {"Brussels Museums"}
FOIRE = re.compile(r"(?i)\b(winter ?fair|foire|kermesse|winterpret|winter wonderland|plaisirs d.hiver|(?:march[ée]|village) de no[eë]l|kerstmarkt|christmas market)\b")


def fusionne(evs):
    """Deux annonces de la même séance au même endroit : on garde la plus complète, on complète l'autre."""
    evs.sort(key=lambda e: (e["d"][:10], e["s"])); out, jour, cour = [], [], None; perm = []
    note = lambda e: (e.get("h", 1), "p" in e, not e.get("b"), e.get("_o", 0) * -1, len(e["n"]) < 90)
    n = 0
    for e in evs:
        if e.get("k"):
            j = next((x for x in perm if loin(x, e) < 200 and proche(x["n"], e["n"])), None)
            if j is None: perm.append(e); out.append(e); continue
        else:
            if e["d"][:10] != cour: cour, jour = e["d"][:10], []
            j = next((x for x in jour if loin(x, e) < 200 and proche(x["n"], e["n"]) and (x["d"] == e["d"] or x.get("h") == 0 or e.get("h") == 0)), None)
            if j is None: jour.append(e); out.append(e); continue
        n += 1
        propre = next((x["c"] for x in (j, e) if x.get("q") not in MULTI), None)          # la salle sait mieux qu'un agenda général si c'est un film ou un concert
        if propre: j["c"] = e["c"] = propre
        if note(e) > note(j):
            for k in ("p", "x", "f", "o", "oh"):
                if k in j and k not in e: e[k] = j[k]
            j.clear(); j.update(e)
        else:
            for k in ("p", "x", "f", "oh"):
                if k in e and k not in j: j[k] = e[k]
    return out, n


def main():
    r = json.load(open(f("recolte.json"), encoding="utf-8"))
    try: v = json.load(open(f("agenda.json"), encoding="utf-8"))
    except Exception: v = {"evenements": [], "salles": []}
    auj = r["releve"]; mnt = dt.datetime.now(dt.timezone(dt.timedelta(hours=1)))
    ev, bilan, gardees = r["evenements"], r["salles"], []
    avant = {}
    for e in v["evenements"]:
        if e.get("q") and (e["f"] if e.get("k") else e["d"])[:10] >= auj: avant.setdefault(e["q"], []).append(e)
    if r.get("partiel"):                            # on n'a relu que quelques lieux : les autres restent tels quels
        vus = {b["salle"] for b in bilan}
        for q, l in avant.items():
            if q not in vus: ev += l
        bilan = [b for b in v.get("salles", []) if b["salle"] not in vus] + bilan
    panne = lambda b: any(re.search(r"injoignable|muet|-> (?:0|202|403|429|5\d\d)\b", x) for x in b.get("soucis", []))
    for b in bilan:                                 # « q » : la source ; c'est elle qui se tait, pas la salle
        if b["n"] == 0 and b["salle"] in avant and "gardé" not in " ".join(b.get("soucis", [])) and (len(avant[b["salle"]]) >= 5 or panne(b)) and not (r.get("partiel") and b["salle"] not in vus):
            jours = (dt.date.fromisoformat(auj) - dt.date.fromisoformat(min(e.get("vu", auj) for e in avant[b["salle"]]))).days
            if jours <= 10:
                ev += avant[b["salle"]]; gardees.append(b["salle"]); b["soucis"] = b.get("soucis", []) + ["gardé du relevé précédent (%d jours)" % jours]
    ev, doubles = fusionne(ev)
    for e in ev:                                    # un marché d'hiver n'est ni un concert ni une exposition
        if e.get("k") and e["c"] in ("Concert", "Théâtre", "Rencontre", "Expo") and FOIRE.search(e["n"]): e["c"] = "Festival"
    if len(v["evenements"]) >= 200 and len(ev) < 0.5 * len(v["evenements"]):
        print("::error::chute de %d à %d séances : on garde le relevé précédent" % (len(v["evenements"]), len(ev))); return 1
    if len(ev) < 100: print("::error::relevé trop maigre (%d)" % len(ev)); return 1
    ev.sort(key=lambda e: (e["d"], e["s"]))
    json.dump({"genere": mnt.strftime("%Y-%m-%dT%H:%M:%S%z"), "source": "https://github.com/vanstiphouts-blip/sunbird-agenda",
               "licence": "Titres, dates et lieux relevés sur les pages publiques des organisateurs. Chaque entrée renvoie à la page officielle. Adresses : UrbIS (Paradigm), CC-BY 4.0.",
               "horizon_jours": 120, "salles": bilan, "evenements": ev}, open(f("agenda.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("%d séances, %d titres, %d lieux ; %d doublons fondus%s ; %.0f ko" % (len(ev), len({(e["n"], e["s"]) for e in ev}), len({e.get("b") or e["s"] for e in ev}), doubles, " ; gardées : " + ", ".join(gardees) if gardees else "", os.path.getsize(f("agenda.json")) / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""De la récolte au fichier que lit l'app.

    python3 publier.py            # recolte.json + agenda.json de la veille -> agenda.json

- Un même spectacle annoncé par deux sources (la salle et les musées bruxellois, le KVS et le Théâtre
  National pour une coproduction jouée au même endroit) n'apparaît qu'une fois.
- Une salle qui se tait d'un coup garde ses dates de la veille pendant dix jours, quarante-cinq si son site ne
  répond pas à la machine de nuit, ou lui refuse l'entrée : un site qui change de forme ne doit pas vider l'agenda. Le compte rendu le dit, et la veille du lundi ouvre un ticket.
- Un relevé manifestement cassé (moins de la moitié de la veille) est refusé.
- connus.json retient, soixante jours, l'empreinte des titres déjà vus : ce qui apparaît porte pendant trois
  semaines la date de sa première annonce (« nv »), et l'app sait dire ce qui est nouveau. nouveau.json n'a que
  les annonces des dix derniers jours : c'est tout ce que télécharge, une fois par jour, un téléphone qui suit une salle.
"""
import datetime as dt
import difflib
import hashlib
import json
import math
import os
import re
import sys
import unicodedata

import styles

ICI = os.path.dirname(os.path.abspath(__file__))
HORIZON = 120          # jours : ce que le relevé regarde (recolte.HORIZON) et ce que l'agenda annonce
f = lambda n: os.path.join(ICI, n)


def cle(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))
    return {re.sub(r"(?<=\w{4})[sx]$", "", m) for m in re.findall(r"[a-z0-9]+", t) if len(m) > 2 and m not in ("les", "des", "the", "van", "het", "een", "avec", "par", "and", "pour", "une", "visite", "expo", "exposition")}


def serre(t):
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c)))


def proche(a, b):
    if len(serre(a)) > 5 and serre(a) == serre(b): return True          # « Beauty Salon », « Beautysalon »
    x, y = cle(a), cle(b)
    if not x or not y: return a.lower() == b.lower()
    return len(x & y) / min(len(x), len(y)) >= 0.7


def jumelles(a, b):
    """La même exposition, dont l'un des deux a mal recopié le titre : mêmes dates à trois jours près, et un long mot presque pareil (« ECHnotOXIC », « TECHnotOXIC »). Rend ces deux mots."""
    e = lambda x, y: abs((dt.date.fromisoformat(x[:10]) - dt.date.fromisoformat(y[:10])).days)
    if a["c"] != "Expo" or b["c"] != "Expo" or e(a["d"], b["d"]) > 3 or e(a["f"], b["f"]) > 3: return None
    M = lambda t: [m for m in re.findall(r"\w+", t) if len(m) >= 8]
    return next(((x, y) for x in M(a["n"]) for y in M(b["n"]) if x.lower() != y.lower() and difflib.SequenceMatcher(None, x.lower(), y.lower()).ratio() >= 0.88), None)


def loin(a, b):
    return math.hypot((a["lat"] - b["lat"]) * 111200, (a["lon"] - b["lon"]) * 70300)


MULTI = {"Brussels Museums", "Culture à Ixelles", "Commune de Woluwe-Saint-Pierre", "Commune d'Anderlecht", "Commune de Saint-Josse"}
FOIRE = re.compile(r"(?i)\b(winter ?fair|foire|kermesse|winterpret|winter wonderland|plaisirs d.hiver|(?:march[ée]|village) de no[eë]l|kerstmarkt|christmas market)\b")


def une_seule_place(evs):
    """Une même séance ne se joue pas à deux endroits. Quand deux sources se contredisent, la salle qui l'annonce chez elle, ou qui écrit où elle joue,
    l'emporte sur l'agenda général et sur la maison qui coproduit sans rien préciser. Le reste est signalé, pas tranché."""
    par = {}
    for e in evs:
        if not e.get("k") and e.get("h") != 0: par.setdefault(e["d"], []).append(e)
    mort, vus = set(), []
    for d, l in par.items():
        for i, a in enumerate(l):
            for b in l[i + 1:]:
                if id(a) in mort or id(b) in mort or a["q"] == b["q"] or loin(a, b) < 200: continue
                x, y = cle(a["n"]), cle(b["n"])
                if not x or not y or not (x == y or min(len(x), len(y)) >= 2 and len(x & y) / min(len(x), len(y)) >= 0.7): continue
                if VAGUE.match(a["n"]) or VAGUE.match(b["n"]): continue
                fort = lambda e: (e["q"] not in MULTI) * 2 + e.get("_z", 0)
                if fort(a) != fort(b): p = a if fort(a) < fort(b) else b; mort.add(id(p))
                else: vus.append("%s %s : %s ou %s ?" % (d, a["n"][:40], a.get("b") or a["s"], b.get("b") or b["s"]))
    for v in list(dict.fromkeys(vus))[:20]: print("  deux endroits :", v)
    return [e for e in evs if id(e) not in mort], len(mort)


def une_seule_heure(evs):
    """Le même titre, le même soir, dans la même salle, à une heure près : c'est la même séance. L'heure de la salle fait foi ;
    si elle ne donne que l'ouverture des portes, l'autre source donne le début."""
    par, mort = {}, set()
    for e in evs:
        if not e.get("k") and e.get("h") != 0: par.setdefault(e["d"][:10], []).append(e)
    mn = lambda e: int(e["d"][11:13]) * 60 + int(e["d"][14:16]); chez = lambda e: (e["q"] == (e.get("b") or e["s"])) * 4 + (e["q"] not in MULTI) * 2
    faux = set()
    for l in par.values():
        for i, a in enumerate(l):
            for b in l[i + 1:]:
                if a["q"] == b["q"] or loin(a, b) >= 200 or not proche(a["n"], b["n"]) or VAGUE.match(a["n"]) or not 0 < abs(mn(a) - mn(b)) <= 120 or chez(a) == chez(b): continue
                v, x = (a, b) if chez(a) > chez(b) else (b, a)
                if v.get("o") and mn(x) > mn(v) and not x.get("o"): v["d"] = x["d"]; v.pop("o")
                faux.add((x["q"], v["q"], tuple(sorted(cle(v["n"])))))
    for l in par.values():                          # une source prise en défaut sur un titre l'est sans doute sur ses autres soirs
        for x in l:
            if any(x["q"] == q and any(v["q"] == w and set(k) == cle(v["n"]) and proche(v["n"], x["n"]) and loin(v, x) < 200 for v in l) for q, w, k in faux): mort.add(id(x))
    return [e for e in evs if id(e) not in mort], len(mort)


VAGUE = re.compile(r"(?i)\W*(?:visites?|ateliers?|stages?|concerts?|soir[ée]es?|stand[- ]?up|expo\w*|rencontres?|casse[- ]noisettes?|le lac des cygnes|sc[èe]ne ouverte|open mic|jam)\b[^a-z]{0,3}(?:guid[ée]es?|de no[ëe]l|stand[- ]?up)?\W*$")


def prix_de(vers, depuis):
    """Le prix du spectacle vaut mieux que le tarif habituel de la maison (« pm »), qui vaut mieux que rien."""
    if "p" in depuis and ("p" not in vers or "pm" in vers and "pm" not in depuis):
        vers["p"] = depuis["p"]; vers.pop("pm", None)
        if "pm" in depuis: vers["pm"] = 1


def fusionne(evs):
    """Deux annonces de la même séance au même endroit : on garde la plus complète, on complète l'autre."""
    evs, ecartes = une_seule_place(evs); evs, encore = une_seule_heure(evs); ecartes += encore
    evs.sort(key=lambda e: (e["d"][:10], e["s"])); out, jour, cour = [], [], None; perm = []
    note = lambda e: (e.get("h", 1), "p" in e and "pm" not in e, not e.get("b"), e.get("_o", 0) * -1, len(e["n"]) < 90)
    n = 0
    for e in evs:
        if e.get("k"):
            j = next((x for x in perm if loin(x, e) < 200 and (proche(x["n"], e["n"]) or jumelles(x, e))), None)
            if j is None: perm.append(e); out.append(e); continue
        else:
            if e["d"][:10] != cour: cour, jour = e["d"][:10], []
            j = next((x for x in jour if loin(x, e) < 200 and proche(x["n"], e["n"]) and (x["d"] == e["d"] or x.get("h") == 0 or e.get("h") == 0)), None)
            if j is None: jour.append(e); out.append(e); continue
        n += 1
        if e.get("k") and not proche(j["n"], e["n"]) and jumelles(j, e):      # la salle sait écrire le titre de son exposition
            x, y = jumelles(j, e)
            if e["q"] not in MULTI: j["n"] = j["n"].replace(x, y)
            elif j["q"] not in MULTI: e["n"] = e["n"].replace(y, x)
        propre = next((x["c"] for x in (j, e) if x.get("q") not in MULTI), None)          # la salle sait mieux qu'un agenda général si c'est un film ou un concert
        if propre: j["c"] = e["c"] = propre
        if note(e) > note(j):
            prix_de(e, j)
            for k in ("x", "f", "o", "oh", "t", "g"):
                if k in j and k not in e: e[k] = j[k]
            j.clear(); j.update(e)
        else:
            prix_de(j, e)
            for k in ("x", "f", "oh", "t", "g"):
                if k in e and k not in j: j[k] = e[k]
    # « du 18 février au 27 mars » chez l'un, chaque soir chez l'autre : les soirs valent mieux
    par = {}
    for e in out:
        if not e.get("k"): par.setdefault(e["d"][:7], []).append(e)
    trop = {id(e) for e in out if e.get("k") and (e["c"] not in ("Expo", "Festival", "Visite") and "oh" not in e or e["d"][:10] == e["f"][:10])
            and any(e["d"][:10] <= x["d"][:10] <= e["f"][:10] and loin(e, x) < 200 and proche(e["n"], x["n"]) for m, l in par.items() if e["d"][:7] <= m <= e["f"][:7] for x in l)}
    out = [e for e in out if id(e) not in trop]; n += len(trop)
    # « tous les vendredis à 17 h », sur l'agenda d'une commune : pas à Noël ni au nouvel an, sauf mention contraire, et l'on ne l'a pas
    fois = {}
    for e in out:
        if e.get("q") in MULTI and not e.get("k"): fois.setdefault((e["n"], e["s"]), set()).add(dt.date.fromisoformat(e["d"][:10]))
    semaine = {k for k, s in fois.items() if len(s) >= 8 and len({d.weekday() for d in s}) <= 3 and (max(s) - min(s)).days >= 49}      # un cirque de Noël qui joue le 25 l'écrit, lui
    out = [e for e in out if not ((e["n"], e["s"]) in semaine and e["d"][5:10] in ("12-25", "01-01") and e.get("q") in MULTI)]
    for e in out:
        e.pop("_z", None)
        if e["c"] == "Concert" and "t" not in e:          # le titre, ou ce que la maison joue toujours : le Conservatoire, la Jazz Station
            s = styles.lit([], e["n"], e["s"])
            if s: e["t"] = " ".join(s)
    return out, n + ecartes


def partielles(ev, avant, lues, auj, jours=10):
    """Une source lue à moitié : le site a répondu, puis plus. Quand plus d'un quart de ses fiches disparaissent d'une nuit à l'autre, celles qui manquent gardent
    leurs dates dix jours au plus, avec leur jour de relevé. Une fiche relue fait foi, elle. Rend les séances à remettre, et combien de fiches par source."""
    J, out, dit = dt.date.fromisoformat(auj), [], {}; ici = {}
    for e in ev: ici.setdefault(e["q"], set()).add(e.get("u"))
    for q, l in avant.items():
        U = {e.get("u") for e in l}
        if q not in lues or len(U) < 8 or len(U & ici.get(q, set())) >= 0.75 * len(U): continue
        k = [e for e in l if e.get("u") not in ici.get(q, set()) and (J - dt.date.fromisoformat(e.get("vu", auj))).days <= jours]
        if k: out += k; dit[q] = len({e.get("u") for e in k})
    return out, dit


def partis(ev, avant, lues, anciens, auj, jours=30):
    """Les séances que leur salle n'annonce plus : là hier, absentes ce matin, alors que tout le site a été lu. Annulée, reportée, ou retirée pour une autre raison : on ne sait pas laquelle,
    et l'app dit seulement « vérifiez », à qui avait posé un rappel ou gardé le spectacle. « r » : la nouvelle date, quand il n'y en a qu'une. Rend la liste, trente jours au plus, sans ce qui est revenu."""
    J = dt.date.fromisoformat(auj); cle = lambda e: (serre(e["n"]), serre(e.get("b") or e["s"])); dates, durees, heures, pages = {}, {}, set(), set()
    for e in ev:
        if e.get("k"): durees.setdefault(cle(e), []).append((e["d"][:10], (e.get("f") or e["d"])[:10]))
        else: dates.setdefault(cle(e), set()).add(e["d"][:10]); heures.add((cle(e)[1], e["d"])); pages.add((e.get("u"), e["d"][:10]))
    def la(k, d, u=None):                        # au même titre ce jour-là, dans une période, sur la même page, ou sous un autre titre à la même heure au même endroit
        return d[:10] in dates.get(k, ()) or any(a <= d[:10] <= b for a, b in durees.get(k, ())) or (u, d[:10]) in pages or not d.endswith("T00:00") and (k[1], d) in heures
    out = [x for x in anciens if x["d"][:10] >= auj and (J - dt.date.fromisoformat(x["le"])).days <= jours and not la((serre(x["n"]), serre(x["s"])), x["d"])]
    dits = {(serre(x["n"]), serre(x["s"]), x["d"][:10]) for x in out}
    for q, l in avant.items():
        if q not in lues: continue
        manque = [e for e in l if not e.get("k") and e["d"][:10] > auj and not la(cle(e), e["d"], e.get("u"))]
        if len(manque) > max(8, 0.25 * len(l)): continue      # une page qui change de forme, pas trente annulations d'un coup
        for e in manque:
            k = cle(e) + (e["d"][:10],)
            if k in dits: continue
            dits.add(k); avait = {x["d"][:10] for x in l if cle(x) == k[:2]}; neuves = sorted(d for d in dates.get(k[:2], ()) if d > auj and d not in avait)
            out.append(dict({"n": e["n"], "s": e.get("b") or e["s"], "d": e["d"], "le": auj}, **({"r": neuves[0]} if len(neuves) == 1 else {})))
    return sorted(out, key=lambda x: (x["d"], x["s"], x["n"]))


def annonces(ev, connus, sources, auj, veille, horizon=120):
    """« nv » : le jour où un titre est apparu, pendant trois semaines. N'est pas une annonce ce qui entre seulement dans la fenêtre des quatre mois,
    ce que donne une source qui n'avait rien en ligne la veille (lue pour la première fois, ou revenue d'une panne), ni une page entière qui change de forme d'un jour à l'autre,
    ou qu'on lit soudain bien plus loin : vingt titres d'un coup, un tiers du programme. Rend les empreintes à garder."""
    J = dt.date.fromisoformat(auj); par = {}
    for e in ev:
        e.pop("nv", None); par.setdefault(hashlib.md5((serre(e["n"]) + "|" + serre(e.get("b") or e["s"])).encode()).hexdigest()[:8], []).append(e)
    inconnus, total = {}, {}
    for k, l in par.items():
        total[l[0]["q"]] = total.get(l[0]["q"], 0) + 1
        if k not in connus: inconnus.setdefault(l[0]["q"], []).append(k)
    fenetre = (dt.date.fromisoformat(veille) + dt.timedelta(days=horizon - 1)).isoformat() if veille else ""
    for q, ks in inconnus.items():
        refonte = q not in sources or len(ks) >= 8 and len(ks) >= 0.6 * total[q] or len(ks) >= 20 and len(ks) >= 0.33 * total[q]
        ouverte = lambda l: all(e.get("k") and e["d"][:10] < (J - dt.timedelta(days=7)).isoformat() for e in l)      # une exposition ouverte depuis des semaines n'est plus une annonce
        for k in ks: connus[k] = ["" if not veille or refonte or ouverte(par[k]) or min(e["d"][:10] for e in par[k]) >= fenetre else auj, auj]
    for k, l in par.items():
        connus[k][1] = auj
        if connus[k][0] and (J - dt.date.fromisoformat(connus[k][0])).days <= 21:
            for e in l: e["nv"] = connus[k][0]
    return {k: x for k, x in sorted(connus.items()) if (J - dt.date.fromisoformat(x[1])).days <= 60}


COMMUNES = {1000: "Bruxelles Brussel", 1020: "Laeken Laken", 1030: "Schaerbeek Schaarbeek", 1040: "Etterbeek", 1050: "Ixelles Elsene", 1060: "Saint-Gilles Sint-Gillis", 1070: "Anderlecht", 1080: "Molenbeek", 1081: "Koekelberg",
            1082: "Berchem-Sainte-Agathe Sint-Agatha-Berchem", 1083: "Ganshoren", 1090: "Jette", 1120: "Neder-Over-Heembeek", 1130: "Haren", 1140: "Evere", 1150: "Woluwe-Saint-Pierre Sint-Pieters-Woluwe", 1160: "Auderghem Oudergem",
            1170: "Watermael-Boitsfort Watermaal-Bosvoorde", 1180: "Uccle Ukkel", 1190: "Forest Vorst", 1200: "Woluwe-Saint-Lambert Sint-Lambrechts-Woluwe", 1210: "Saint-Josse Sint-Joost"}


def nouveautes(ev, auj, jours=10):
    """Une ligne par titre annoncé depuis dix jours, à sa première date ; « j » : combien de dates, « m » : la commune, dans les deux langues."""
    J = dt.date.fromisoformat(auj); vus = {}
    for e in sorted(ev, key=lambda e: e["d"]):
        if not e.get("nv") or (J - dt.date.fromisoformat(e["nv"])).days > jours: continue
        lieu = e.get("b") or e["s"]; k = (serre(e["n"]), serre(lieu))
        if k in vus: vus[k]["j"] += 1; continue
        x = {c: e[c] for c in ("n", "c", "d", "f", "k", "h", "x", "t", "p", "g", "a", "lat", "lon", "nv") if c in e}
        x.update(s=lieu, j=1, m=COMMUNES.get(int(([0] + re.findall(r"\b1[012]\d0\b|\b108[123]\b", e.get("a", "")))[-1]), ""))
        if e.get("b"): x["o"] = e["s"]
        vus[k] = x
    return list(vus.values())


def horizon(ev, auj, marge=14):
    """(les séances gardées, celles qui commencent au-delà de l'horizon). Dernier filet : aucune séance n'est annoncée plus de cent vingt jours à l'avance,
    donc une séance datée plus loin est une date mal lue. Le 1er janvier 2027, un festival fini le 30 décembre s'est retrouvé annoncé pour décembre suivant,
    et la règle qui garde dix jours les séances d'une source devenue muette l'aurait gardé. Une exposition (« k ») commence dans le passé : elle n'est pas concernée."""
    haut = (dt.date.fromisoformat(auj) + dt.timedelta(days=HORIZON + marge)).isoformat()
    loin = [e for e in ev if not e.get("k") and e["d"][:10] > haut]
    return ([e for e in ev if e.get("k") or e["d"][:10] <= haut], loin) if loin else (ev, [])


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
    panne = lambda b: any(re.search(r"injoignable|muet|l'interdit|-> (?:-1|0|202|403|429|5\d\d)\b", x) for x in b.get("soucis", []))
    for b in bilan:                                 # « q » : la source ; c'est elle qui se tait, pas la salle
        if b["n"] == 0 and b["salle"] in avant and "gardé" not in " ".join(b.get("soucis", [])) and (len(avant[b["salle"]]) >= 5 or panne(b)) and not (r.get("partiel") and b["salle"] not in vus):
            jours = (dt.date.fromisoformat(auj) - dt.date.fromisoformat(min(e.get("vu", auj) for e in avant[b["salle"]]))).days
            # la page n'a pas pu être relue (panne, ou refus fait à la machine de nuit) : ses dates annoncées restent vraies plus longtemps, et l'app dit de quand elles datent
            if jours <= (45 if panne(b) else 10):
                ev += avant[b["salle"]]; gardees.append(b["salle"]); b["soucis"] = b.get("soucis", []) + ["gardé du relevé précédent (%d jours)" % jours]
    lues = {b["salle"] for b in bilan if b["n"] and not (r.get("partiel") and b["salle"] not in vus)}
    manque, dit = partielles(ev, avant, lues, auj); ev += manque
    for b in bilan:
        if b["salle"] in dit: b["soucis"] = b.get("soucis", []) + ["%d fiches non relues, gardées" % dit[b["salle"]]]
    if dit: print("lues à moitié : " + ", ".join("%s (%d fiches gardées)" % x for x in dit.items()))
    ev, doubles = fusionne(ev)
    ev, loin = horizon(ev, auj)
    if loin: print("::warning::%d séances au-delà de l'horizon retirées : %s" % (len(loin), ", ".join(sorted({e.get("q") or e["s"] for e in loin}))))
    for e in ev:                                    # un marché d'hiver n'est ni un concert ni une exposition
        if e.get("k") and e["c"] in ("Concert", "Théâtre", "Rencontre", "Expo") and FOIRE.search(e["n"]): e["c"] = "Festival"
        if re.match(r"(?i)\W*feux? d.artifice", e["n"]): e["c"] = "Festival"
    if len(v["evenements"]) >= 200 and len(ev) < 0.5 * len(v["evenements"]):
        print("::error::chute de %d à %d séances : on garde le relevé précédent" % (len(v["evenements"]), len(ev))); return 1
    if len(ev) < 100: print("::error::relevé trop maigre (%d)" % len(ev)); return 1
    ev.sort(key=lambda e: (e["d"], e["s"]))
    try: connus = json.load(open(f("connus.json"), encoding="utf-8"))
    except Exception: connus = {}
    connus = annonces(ev, connus, set(avant), auj, v.get("genere", "")[:10] if connus else "")
    sans = [k for k in ("n", "u", "c", "d", "s", "q", "lat", "lon", "a") if sum(k in e for e in ev) < 0.95 * len(ev)]
    if sans: print("::error::champs perdus en route : %s ; on garde le relevé précédent" % ", ".join(sans)); return 1
    json.dump(connus, open(f("connus.json"), "w", encoding="utf-8"), separators=(",", ":"), indent=0)
    try: plus_la = partis(ev, avant, lues - set(gardees) - set(dit), v.get("partis") or [], auj)
    except Exception as x: print("::warning::séances parties : %s" % x); plus_la = v.get("partis") or []
    if plus_la: print("%d séances ne sont plus annoncées : %s" % (len(plus_la), " ; ".join("%s, %s, %s" % (x["d"][:10], x["n"][:40], x["s"]) for x in plus_la if x["le"] == auj)[:900]))
    json.dump({"genere": mnt.strftime("%Y-%m-%dT%H:%M:%S%z"), "le": auj, "l": nouveautes(ev, auj), "x": plus_la}, open(f("nouveau.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump({"genere": mnt.strftime("%Y-%m-%dT%H:%M:%S%z"), "source": "https://github.com/vanstiphouts-blip/sunbird-agenda",
               "licence": "Titres, dates et lieux relevés sur les pages publiques des organisateurs. Chaque entrée renvoie à la page officielle. Adresses : UrbIS (Paradigm), CC-BY 4.0.",
               "horizon_jours": HORIZON, "salles": bilan, "partis": plus_la, "evenements": ev}, open(f("agenda.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("%d séances, %d titres, dont %d nouveaux, %d lieux ; %d doublons fondus%s ; %.0f ko" % (len(ev), len({(e["n"], e["s"]) for e in ev}), len({(e["n"], e["s"]) for e in ev if e.get("nv") == auj}), len({e.get("b") or e["s"] for e in ev}), doubles, " ; gardées : " + ", ".join(gardees) if gardees else "", os.path.getsize(f("agenda.json")) / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""Ce qui a changé dans les bars, cafés et restaurants de la Région depuis la dernière version de l'app : horaires, noms, terrasses, fermetures, nouveaux lieux.

L'app emporte ses fiches ; entre deux versions, un horaire change, un bar ferme, un autre ouvre. Une fois par nuit, ce script demande à OpenStreetMap
l'état du jour, le compare au socle (l'état au moment où les fiches ont été préparées) et n'écrit que les différences, dans etablissements.json.
Rejouer deux fois le même relevé donne le même fichier. Un relevé trop court, ou une vague de disparitions, est refusé : on garde celui de la veille.

    python3 etablissements.py                       relève et écrit
    python3 etablissements.py --fichier resto.json  compare un relevé déjà pris (essais)
"""
import datetime
import gzip
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
UA = "sunbird-agenda/1.0 (fiches de l'app Sunbird; https://github.com/vanstiphouts-blip/sunbird-agenda)"
MIROIRS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
QUOI = '[out:json][timeout:240];area["ISO3166-2"="BE-BRU"]->.a;(nwr(area.a)["amenity"~"^(bar|cafe|pub|restaurant|biergarten|ice_cream|nightclub|food_court|fast_food)$"];);out meta center;'
KIND = {"bar": "Bar", "pub": "Bar", "biergarten": "Bar", "cafe": "Café", "restaurant": "Restaurant", "food_court": "Restaurant", "ice_cream": "Glacier", "fast_food": "Snack"}
OUI = {"yes", "sidewalk", "pedestrian_zone", "terrace", "garden", "rooftop", "roof", "street", "patio", "courtyard", "balcony", "parklet", "street_side", "backyard", "only", "covered"}
VER = {"yes": "y", "limited": "l", "no": "n", "designated": "y"}


def terrasse(t):
    x = str(t.get("outdoor_seating") or "").strip().lower().split(";")[0].strip()
    return "y" if x in OUI else "n" if x in ("no", "none") else ""


def etat(t):
    """Ce que l'app retient d'un lieu : nom, genre, horaire, terrasse, accès, site, téléphone, date de vérification."""
    web = next((t[k][:160] for k in ("website", "contact:website", "url") if t.get(k)), "")
    tel = next((t[k][:60] for k in ("phone", "contact:phone", "mobile") if t.get(k)), "")
    vu = max([str(t[k])[:7] for k in ("check_date", "survey:date", "check_date:opening_hours") if str(t.get(k, ""))[:4].isdigit()] or [""])
    return {"n": (t.get("name") or "")[:80], "k": KIND.get(t.get("amenity"), ""), "h": (t.get("opening_hours") or "")[:240], "t": terrasse(t), "a": VER.get(str(t.get("wheelchair") or "").lower(), ""), "w": web, "p": tel, "c": vu}


def court(s):
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in unicodedata.normalize("NFD", (s or "").lower()) if unicodedata.category(c) != "Mn"))


def loin(a, b):
    return math.hypot((a[0] - b[0]) * 111250, (a[1] - b[1]) * 70300)      # mètres, à la latitude de Bruxelles


def lieu(e):
    return (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])


def releve():
    """L'état du jour, chez le premier miroir qui répond ; ils sont souvent saturés, alors on attend au lieu d'insister."""
    for tour in range(3):
        for m in MIROIRS:
            try:
                r = urllib.request.Request(m, urllib.parse.urlencode({"data": QUOI}).encode(), {"User-Agent": UA})
                d = json.loads(urllib.request.urlopen(r, timeout=270).read())
                if len(d.get("elements", [])) > 3000 and "remark" not in d:
                    print(m.split("/")[2], len(d["elements"]), "objets,", d["osm3s"]["timestamp_osm_base"]); return d
                print(m.split("/")[2], "réponse incomplète :", len(d.get("elements", [])), str(d.get("remark"))[:90])
            except Exception as x:
                print(m.split("/")[2], type(x).__name__, str(x)[:90])
            time.sleep(20)
        time.sleep(120 * (tour + 1))
    return None


def adresse(t):
    rue, num, cp = (t.get("addr:street") or "").split(" - ")[0], t.get("addr:housenumber") or "", t.get("addr:postcode") or ""
    return (rue + (" " + num if num else "") + (", " + cp if re.fullmatch(r"1[0-2]\d0|1[01]8[1-3]", cp) else "")) if rue else ""


def compare(d, socle, avant):
    """Les différences entre le relevé et le socle. `avant` : le fichier de la veille, pour les dates des disparitions."""
    jour = d["osm3s"]["timestamp_osm_base"][:10]; E = {x["type"][0] + str(x["id"]): x for x in d["elements"]}
    V, chg, fin, neuf = socle["v"], {}, {}, []
    actifs = {i: e for i, e in E.items() if (e.get("tags") or {}).get("amenity") in KIND or (e.get("tags") or {}).get("amenity") == "nightclub"}
    grille = {}
    for i, e in actifs.items(): a = lieu(e); grille.setdefault((int(a[0] * 1000), int(a[1] * 700)), []).append((i, a, court(e["tags"].get("name"))))
    def pres(p, r):
        o = [q for x in (-1, 0, 1) for y in (-1, 0, 1) for q in grille.get((int(p[0] * 1000) + x, int(p[1] * 700) + y), [])]
        return [q for q in o if loin(p, q[1]) < r]
    pris = {}                                             # nouvel objet → fiche connue qu'il remplace
    for i, (la, lo, *b) in V.items():
        base = dict(zip("nkhtawpc", b)); e = actifs.get(i)
        if e is None:                                     # l'objet a disparu : refait à neuf sous un autre numéro, ou lieu fermé ?
            c = [q for q in pres((la, lo), 60) if q[2] and q[2] == court(base["n"]) and q[0] not in V]
            if c: i2 = min(c, key=lambda q: loin((la, lo), q[1]))[0]; pris[i2] = i; e = actifs[i2]
            else: fin[i] = (avant.get("fin") or {}).get(i, jour); continue
        n = etat(e["tags"]); x = {k: v for k, v in n.items() if v != base[k] and (v or k in "htawp")}
        if not n["n"]: x.pop("n", None)
        if e["tags"].get("amenity") == "nightclub": x.pop("k", None)
        if x: x["o"] = int(e["timestamp"][:4]); chg[i] = x
    for i in socle["partis"]:                             # donnés pour fermés dans l'app, et revenus depuis
        if i in actifs: chg[i] = {**etat(actifs[i]["tags"]), "o": int(actifs[i]["timestamp"][:4]), "r": 1}
    B = socle["bce"]
    for i, e in actifs.items():
        t = e["tags"]
        if i in V or i in pris or i in socle["partis"] or t.get("amenity") not in KIND or not t.get("name"): continue
        if t["amenity"] == "fast_food" and terrasse(t) != "y": continue                         # les snacks : seulement ceux qui ont une terrasse
        p, nm = lieu(e), court(t["name"])
        if any(q[0] != i and q[2] == nm and (q[0] in V or q[0] in pris or q[0] < i) for q in pres(p, 35)): continue      # le même lieu, dessiné deux fois
        s = etat(t); s["o"] = int(e["timestamp"][:4]); c = [b for b in B if abs(b[2] - p[0]) < 6e-4 and court(b[1]) == nm and loin((b[2], b[3]), p) < 60]
        if c: chg[min(c, key=lambda b: loin((b[2], b[3]), p))[0]] = s; continue                 # connu jusque-là du seul registre des entreprises
        neuf.append({"i": i, "la": round(p[0], 6), "lo": round(p[1], 6), "ad": adresse(t), **{k: v for k, v in s.items() if v}})
    hier = {q["i"]: q.get("d") for q in avant.get("neuf") or []}
    for q in neuf: q["d"] = hier.get(q["i"]) or jour
    return {"socle": socle["le"], "le": jour, "source": "© contributeurs OpenStreetMap, ODbL", "chg": dict(sorted(chg.items())), "fin": dict(sorted(fin.items())), "neuf": sorted(neuf, key=lambda q: (q["d"], q["i"]), reverse=True)}


def main():
    f = os.path.join(ICI, "etablissements.json"); socle = json.loads(gzip.open(os.path.join(ICI, "socle_lieux.json.gz")).read())
    try: avant = json.load(open(f, encoding="utf-8"))
    except Exception: avant = {}
    if avant.get("socle") != socle["le"]: avant = {}
    d = json.load(open(sys.argv[sys.argv.index("--fichier") + 1])) if "--fichier" in sys.argv else releve()
    if d is None: print("aucun miroir n'a répondu : on garde le relevé de la veille"); return
    if len(d["elements"]) < socle["n"] * .93: print("relevé trop court (", len(d["elements"]), "pour", socle["n"], ") : refusé"); return
    r = compare(d, socle, avant); partis = len(r["fin"]) - len(avant.get("fin") or {})
    if partis > 60: print(partis, "disparitions d'un coup : refusé, à regarder de près"); sys.exit(1)
    json.dump(r, open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(r["le"], ":", len(r["chg"]), "fiches changées,", len(r["fin"]), "disparues,", len(r["neuf"]), "nouvelles ;", os.path.getsize(f) // 1000, "Ko")


if __name__ == "__main__":
    main()

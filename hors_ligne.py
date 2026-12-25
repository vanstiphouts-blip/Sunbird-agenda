#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rejouer un relevé sans réseau, sur les fiches déjà lues (fiches_cache.json) : pour comparer deux versions du lecteur.

    python3 hors_ligne.py avant.json     # puis on change recolte.py, et :
    python3 hors_ligne.py apres.json
"""
import collections
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

import recolte as R

ICI = os.path.dirname(os.path.abspath(__file__))


def main(sortie):
    C = json.load(open(R.CACHE, encoding="utf-8")); jour = max(f["lu"] for f in C.values()); auj = dt.date.fromisoformat(jour)
    for f in C.values(): f["lu"] = jour; f["frais"] = 9
    lieux = json.load(open(os.path.join(ICI, "lieux.json"), encoding="utf-8"))
    R.SALLES[:] = R.ou.SALLES[:] = [(l["nom"], re.compile(l["alias"], re.I), l["lat"], l["lon"]) for l in lieux if l.get("alias")] + [(n, re.compile(r, re.I), la, lo) for n, r, la, lo in json.load(open(os.path.join(ICI, "ailleurs.json"), encoding="utf-8"))]
    R.CATS.update({l["nom"]: l["cat"] for l in lieux}); hote = lambda u: urllib.parse.urlparse(u).netloc.replace("www.", ""); par = collections.defaultdict(list)
    for u in C: par[hote(u)].append(u)
    out = []
    for l in lieux:
        if l.get("api"): continue
        L = par.get(hote(l["listes"][0].replace("%Y", "2026").replace("%m", "12").replace("%d", "1")), [])
        page = "<html><body>" + "".join('<p><a href="%s">x</a></p>' % u for u in L) + "</body></html>"
        R.lire = lambda u, page=page: (200, u, page)
        try: E, n = R.recolte(dict(l, json_liens=None), auj, dict(C))
        except Exception as e: print("  ", l["nom"], repr(e)); continue
        for e in E:
            e["n"], et = R.etat_titre(e["n"])
            if et == "a": continue
            if et: e["x"] = 1
            x = e.pop("l", None) or (l["lat"], l["lon"]); e["b"] = x[2] if len(x) > 2 and x[2] else ""; e["z"] = e.pop("_z", 0); e["q"] = l["nom"]; e["s"] = e.pop("_s", None) or l["nom"]; e.pop("_a", None); e["lat"], e["lon"] = x[0], x[1]; out.append(e)
        if any("situer" in x for x in n): print("  ", l["nom"], [x for x in n if "situer" in x])
    json.dump(out, open(sortie, "w", encoding="utf-8"), ensure_ascii=False, indent=0); print(len(out), "séances de", len({e["q"] for e in out}), "lieux, au", jour)


if __name__ == "__main__":
    main(sys.argv[1])

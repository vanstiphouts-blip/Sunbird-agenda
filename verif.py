#!/usr/bin/env python3
"""Tire des séances au hasard et relit leur page officielle : le jour et l'heure annoncés y sont-ils écrits ?
    python3 verif.py [nombre] [graine]
Ce qui ne s'y retrouve pas est affiché avec un extrait, pour juger à l'œil : une page peut écrire la date dans une image ou la remplir après coup."""
import json, os, random, re, sys, datetime as dt, concurrent.futures as cf
import recolte as R
from dates import sans_accent
ICI = os.path.dirname(os.path.abspath(__file__)); N = int(sys.argv[1]) if len(sys.argv) > 1 else 60; random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
MOIS = "janvier|january|januari|jan fevrier|february|februari|fevr|fev|feb mars|march|maart|mar|mrt avril|april|avr|apr mai|may|mei juin|june|juni|jun juillet|july|juli|juil|jul aout|august|augustus|aug septembre|september|sept|sep octobre|october|oktober|oct|okt novembre|november|nov decembre|december|dec".split(" ")
A = json.load(open(os.path.join(ICI, "agenda.json"), encoding="utf-8")); auj = dt.date.today()
E = [e for e in A["evenements"] if not e.get("k") and e["d"][:10] >= auj.isoformat()]; par = {}
for e in E: par.setdefault(e["q"], []).append(e)
Q = sorted(par); T = []                                       # chaque salle a sa chance, pas seulement celles qui ont mille séances
while len(T) < N: q = random.choice(Q); T.append(random.choice(par[q]))


def voit(e):
    c, _, h = R.lire(e["u"])
    if c != 200: return e, "page -> %s" % c, ""
    d = dt.date.fromisoformat(e["d"][:10]); t = sans_accent(re.sub(r"\s+", " ", re.sub(r"(?s)<style.*?</style>", " ", h))); m = MOIS[d.month - 1]
    jour = re.search(r"(?<!\d)0?%d(?:er|e|st|nd|rd|th|\.)?\s*(?:-|&|et|,|/|\s|au|>|\d)*\s*(?:%s)" % (d.day, m), t) or re.search(r"(?:%s)\.?\s*0?%d(?!\d)" % (m, d.day), t) or re.search(r"(?<!\d)0?%d\s?[./-]\s?0?%d(?!\d)" % (d.day, d.month), t) or re.search(r"20\d\d-%02d-%02d" % (d.month, d.day), t) or re.search(r"20\d\d%02d%02d" % (d.month, d.day), t)
    if e.get("h") == 0: heure = True
    else:
        hh, mm = int(e["d"][11:13]), int(e["d"][14:16]); h12 = hh % 12 or 12
        heure = re.search(r"(?<!\d)0?%d\s?[h:.u]\s?%s" % (hh, "(?:00)?(?!\\d)" if mm == 0 else "%02d" % mm), t) or re.search(r"(?<!\d)%d(?:[:.]%02d)?\s?(?:%s)" % (h12, mm, "am|a\\.m" if hh < 12 else "pm|p\\.m"), t)
    if jour and heure: return e, "", ""
    k = re.search(m, t); return e, ("jour absent " if not jour else "") + ("heure absente" if not heure else ""), t[max(0, k.start() - 60):k.start() + 90] if k else ""


with cf.ThreadPoolExecutor(8) as ex: L = list(ex.map(voit, T))
ko = [x for x in L if x[1]]
for e, p, x in ko: print("%-26s %s %s | %s\n    %s\n    %s" % (e["q"][:26], e["d"], e["n"][:46], p, e["u"], x))
print("%d séances relues, %d confirmées, %d à regarder" % (len(L), len(L) - len(ko), len(ko)))

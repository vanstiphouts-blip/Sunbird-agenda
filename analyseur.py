#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analyse le site d'un lieu et dit si son agenda se lit : par où, et combien d'événements en sortent vraiment.

    python3 analyseur.py https://www.exemple.be
    python3 analyseur.py https://www.exemple.be --nom "Exemple" --categorie Concert --rue "Rue Haute 1" --cp 1000 --ajouter

Il cherche l'interface ouverte des sites WordPress, sinon les pages « agenda », « programme »… et, dans
chacune, les familles de liens qui se répètent. Il lit une douzaine de fiches de chaque famille avec le
même programme que le relevé quotidien et garde celle qui rend le plus d'événements datés à venir.
Sorties : 0 moissonnable, 1 rien d'extrait, 2 le site refuse les lectures automatiques (on n'insiste pas).
"""
import argparse
import collections
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

import recolte as R
from adresse import cherche, situe

PAGES = re.compile(r"(agenda|program|calend|kalender|spectacle|concert|event|evenement|saison|expo|activit|voorstelling|whats?-?on|a-voir|que-faire|bientot|upcoming)", re.I)
VIDE = re.compile(r"(contact|privacy|vie-privee|cookie|mention|newsletter|presse|press|jobs?|equipe|team|login|compte|account|cart|panier|billetterie|tarif|acces|faq|archive|passe|legal|conditions|location|partenaire|soutien|don|wp-|feed|tag|author|category|categorie)", re.I)


def essaie(conf, auj, cache):
    ev, note = R.recolte(conf, auj, cache)
    return [e for e in ev if e.get("k") or e["d"][:10] >= auj.isoformat()], note


def analyse(url, nom, cat, voir=print):
    auj = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).date(); base = dict(nom=nom, cat=cat, lat=50.85, lon=4.35)
    c, vrai, h = R.lire(url)
    if c == -1: return 2, "robots.txt interdit la lecture : on ne passe pas outre", None, ""
    if c == -2: return 2, "le site oppose un défi anti-robot : on ne passe pas outre", None, ""
    if c in (301, 302, 307, 308, 401, 403, 406, 429, 451): return 2, "le site refuse les lectures automatiques (%d)" % c, None, ""
    if c != 200: return 1, "page injoignable (%s)" % c, None, ""
    racine = "%s://%s" % urllib.parse.urlparse(vrai)[:2]; texte = R.texte(R.arbre(h))
    c2, _, t = R.lire(racine + "/wp-json/tribe/events/v1/events?per_page=1")
    if c2 == 200 and '"events"' in t[:20000]:
        conf = dict(base, listes=[racine], motif="-", api="tribe"); ev, _ = essaie(conf, auj, {})
        if len(ev) >= 3: return 0, "interface ouverte de WordPress", (conf, ev), texte
    pages = [vrai]
    d0 = R.arbre(h); pied = R.socle(d0, vrai)
    for a in d0.iter("a"):
        y = urllib.parse.urljoin(pied, a.get("href") or ""); q = urllib.parse.urlparse(y)
        if y.startswith(racine) and PAGES.search(q.path) and not VIDE.search(q.path) and q.path.count("/") <= 3 and y.split("#")[0] not in pages: pages.append(y.split("#")[0])
    best, cache = None, {}
    for p in pages[:9]:
        c, v, h = (200, vrai, h) if p == vrai else R.lire(p)
        if c != 200: continue
        fam = collections.defaultdict(set)
        dp = R.arbre(h); pied = R.socle(dp, v)
        for a in dp.iter("a"):
            q = urllib.parse.urlparse(urllib.parse.urljoin(pied, a.get("href") or ""))
            if q.netloc.replace("www.", "") != urllib.parse.urlparse(vrai).netloc.replace("www.", "") or re.search(r"\.(pdf|jpe?g|png|svg|zip)$", q.path, re.I): continue
            s = [x for x in urllib.parse.unquote(q.path).split("/") if x]
            if not s or VIDE.search(q.path): continue
            m = "/" + "/".join(r"\d+" if re.fullmatch(r"\d+", x) else re.escape(x).replace(r"\-", "-") for x in s[:-1]) + ("/" if len(s) > 1 else "") + (r"\d{4}-\d\d-\d\d" if re.fullmatch(r"\d{4}-\d\d-\d\d", s[-1]) else r"[^/]+")
            fam[m].add(q.path)
        for m, l in sorted(fam.items(), key=lambda x: -len(x[1]))[:4]:
            if len(l) < 3 or (best and best[1]["motif"] == m and p in best[1]["listes"]): continue
            conf = dict(base, listes=[p], motif=m, max=12); ev, note = essaie(conf, auj, cache); dates = {e["d"][:10] for e in ev}; titres = {e["n"] for e in ev}
            voir("  %-52s %-34s %3d liens, %2d titres, %2d dates" % (p[-52:], m[:34], len(l), len(titres), len(dates)))
            note_ = min(len(dates), len(titres)) + 0.2 * len(titres)
            if len(titres) >= 3 and len(dates) >= 2 and (not best or note_ > best[0]): best = (note_, conf, ev)
        if best and best[0] >= 10: break
    if not best: return 1, "aucune famille de fiches datées à venir", None, texte
    conf = {k: v for k, v in best[1].items() if k != "max"}
    return 0, "liens %s sur %s" % (conf["motif"], conf["listes"][0]), (conf, best[2]), texte


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("url"); ap.add_argument("--nom", default=""); ap.add_argument("--categorie", default=""); ap.add_argument("--rue", default=""); ap.add_argument("--cp", default=""); ap.add_argument("--ville", default=""); ap.add_argument("--ajouter", action="store_true")
    a = ap.parse_args(); url = a.url if "://" in a.url else "https://" + a.url; nom = a.nom or urllib.parse.urlparse(url).netloc.replace("www.", "").split(".")[0].capitalize()
    code, dit, r, texte = analyse(url, nom, a.categorie or "Concert"); print("\n%s : %s" % (nom, dit))
    if code: return code
    conf, ev = r; print("%d événements à venir dans l'échantillon :" % len(ev))
    for e in ev[:8]: print("   %s  %s%s" % (e["d"].replace("T", " ") if e.get("h", 1) else e["d"][:10] + " heure ?", e["n"][:70], "  (jusqu'au %s)" % e["f"][:10] if e.get("k") else ""))
    g = cherche(a.rue + (", " + a.cp if a.cp else "")) if a.rue else cherche(texte[-3000:]) or cherche(texte)
    if not g: print("Adresse introuvable : précisez --rue et --cp, sans quoi le lieu ne peut pas être placé."); return 1 if a.ajouter else 0
    conf.update(lat=g[0], lon=g[1], rue=g[2]); print("Placé à %s (%.5f, %.5f)" % (g[2], g[0], g[1]))
    if a.ajouter:
        p = os.path.join(R.ICI, "lieux.json"); L = json.load(open(p, encoding="utf-8")); L = [x for x in L if x["nom"] != nom] + [conf]
        json.dump(L, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1); print("Inscrit dans lieux.json : il paraîtra au prochain relevé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

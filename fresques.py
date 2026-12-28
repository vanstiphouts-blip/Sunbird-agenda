#!/usr/bin/env python3
"""Les fresques du Parcours BD et du Parcours Street Art sont-elles encore là ?

Sept pages par nuit, une toutes les deux secondes, robots.txt respecté : le tour complet prend un mois.
Sur la page d'une œuvre effacée, la Ville écrit « N'est plus visible ». On le croit à la deuxième lecture, une autre nuit ;
une page introuvable compte de même. L'app cesse alors de la montrer (clé « fr » des fiches du jour).

fresques.json : {"l": {numéro: adresse de la page}, "e": {numéro: {"n": lectures, "d": dernière}}}
    python3 fresques.py            la part de cette nuit
    python3 fresques.py --essai    essai sans réseau
"""
import datetime
import hashlib
import html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.robotparser

from etablissements import ICI, UA

ETAT = os.path.join(ICI, "fresques.json")
PARTS = 29


def lis():
    try: j = json.load(open(ETAT, encoding="utf-8")); return j["l"], j["e"]
    except Exception: return {}, {}


def etat(texte):
    """Vrai si la page dit que l'œuvre a disparu, faux si elle la décrit, rien si ce n'est pas la page attendue."""
    t = html.unescape(texte).replace("’", "'").replace("\xa0", " ").lower()
    if "n'est plus visible" in t: return True
    return False if "date de création" in t or "date de réalisation" in t or "adresse" in t or "lat :" in t else None


def tour(L, E, jour, lire, attend=time.sleep):
    """Relit la part du jour ; `lire` rend le texte d'une page, ou lève une erreur."""
    part = datetime.date.fromisoformat(jour).toordinal() % PARTS; n = 0
    for i, u in sorted(L.items()):
        q = E.get(i); a_revoir = q and q["n"] == 1 and q["d"] != jour
        if int(hashlib.md5(i.encode()).hexdigest(), 16) % PARTS != part and not a_revoir: continue
        if n: attend(2)
        n += 1
        try: m = etat(lire(u))
        except urllib.error.HTTPError as x: m = True if x.code in (404, 410) else None
        except Exception as x: print(i, type(x).__name__, str(x)[:80]); m = None
        if m is True and not (q and q["d"] == jour): E[i] = {"n": (q["n"] if q else 0) + 1, "d": jour}; print("plus visible,", E[i]["n"], u)
        elif m is False and q: print("revenue :", u); del E[i]
    return n


def partis():
    return sorted(i for i, q in lis()[1].items() if q["n"] >= 2)


def essai():
    L = {"a": "u/a", "b": "u/b", "c": "u/c", "d": "u/d"}; E = {}; pages = {"u/a": "Adresse : rue Haute. N’est plus visible", "u/b": "Date de réalisation 2018, adresse", "u/d": "erreur du serveur"}
    def lire(u):
        if u == "u/c": raise urllib.error.HTTPError(u, 404, "", {}, None)
        return pages[u]
    d0 = datetime.date(2027, 1, 1); vus = 0
    for k in range(PARTS): vus += tour(L, E, (d0 + datetime.timedelta(k)).isoformat(), lire, lambda s: None)
    ok = vus == 4 + 2 and {i: q["n"] for i, q in E.items()} == {"a": 2, "c": 2}
    pages["u/a"] = "Adresse : rue Haute"
    for k in range(PARTS, 2 * PARTS): tour(L, E, (d0 + datetime.timedelta(k)).isoformat(), lire, lambda s: None)
    ok = ok and "a" not in E and E["c"]["n"] == 3
    print("essai :", "bon" if ok else "FAUX", vus, E); return ok


def main():
    from liens import prend
    L, E = lis(); robots = {}
    def lire(u):
        p = urllib.parse.urlsplit(u); b = p.scheme + "://" + p.netloc
        if b not in robots:
            robots[b] = urllib.robotparser.RobotFileParser(); robots[b].parse(prend(b + "/robots.txt", 15)[1].splitlines()); time.sleep(2)
        if not robots[b].can_fetch(UA, u): raise PermissionError("robots.txt")
        return prend(u)[1]
    n = tour(L, E, datetime.date.today().isoformat(), lire)
    json.dump({"l": L, "e": dict(sorted(E.items()))}, open(ETAT, "w", encoding="utf-8"), ensure_ascii=False, indent=0, separators=(",", ":")); print(n, "pages relues sur", len(L), ";", len(partis()), "œuvres disparues")


if __name__ == "__main__":
    if "--essai" in sys.argv: sys.exit(0 if essai() else 1)
    main()

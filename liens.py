# -*- coding: utf-8 -*-
"""Les liens « site » des fiches : un domaine qui expire est vite racheté, souvent par un casino en ligne. Le 24 décembre 2026, 21 bars et restaurants
de Bruxelles avaient un site devenu page de paris, et 100 un domaine disparu.

Chaque nuit, une trentième partie des liens (une cinquantaine de sites, une page chacun, robots.txt respecté). Un lien n'est retiré qu'après deux mauvaises
réponses, à deux nuits différentes ; il revient si le site redevient normal, ou si OpenStreetMap en donne un autre. Un site qui ne répond pas, refuse les
robots ou affiche une erreur ne prouve rien : on n'y touche pas.

    python3 liens.py                 la part de la nuit
    python3 liens.py n123 w456       ces fiches-là seulement, sans rien écrire (essais)

liens.json : { fiche : { u : le lien jugé, m : motif, n : mauvaises réponses de suite, d : date de la dernière, r : lien de remplacement } }"""
import collections
import datetime
import gzip
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor

from etablissements import CHAMPS, ICI, UA

ETAT = os.path.join(ICI, "liens.json")
JEU = re.compile(r"\b(casinos?|slots?|slot\d+|togel|toto\s?(?:4d|togel)|judi|gacor|rtp|jackpot|maxwin|bandar|agen|jeux? d.argent|goksites?|gokken|cruks|betting|bookmakers?|paris sportifs?|bonus de bienvenue|welkomstbonus|roulette|blackjack|free ?spins?|tours gratuits)\b", re.I)
VENTE = re.compile(r"(domain|domaine|domein)[^.]{0,40}(for sale|may be for sale|à vendre|te koop|is parked|has expired|a expiré)|buy this domain|hugedomains|dan\.com|nicsell|sedoparking|account suspended|compte suspendu|this account has been suspended|site internet expir[ée]|hosted by one\.com|webhosting made simple|register\.be parkpage|^site en construction\b.{0,60}besoin d.assistance|web server.s default page|welcome to nginx", re.I)      # et les pages d'attente d'un hébergeur, relues le 27 décembre 2026
PARTS = 30


def prend(u, t=25):
    r = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "fr,nl;q=0.8,en;q=0.6"})
    with urllib.request.urlopen(r, timeout=t) as f: return f.geturl(), f.read(3_000_000).decode(f.headers.get_content_charset() or "utf-8", "replace")


def disparu(hote):
    """Vrai si le domaine n'existe plus, ni avec www ni sans : la réponse NXDOMAIN, et rien d'autre."""
    m = hote.split("."); nu = ".".join(m[-3:] if len(m) > 2 and m[-2] in ("co", "com", "wixsite") else m[-2:])
    for n, t in ((hote, "A"), (nu, "NS"), (nu, "A"), ("www." + nu, "A")):
        try: j = json.loads(prend("https://dns.google/resolve?" + urllib.parse.urlencode({"name": n, "type": t}), 15)[1])
        except Exception: return False
        if j.get("Answer") or j.get("Status") != 3: return False
    return True


def juge(u, nom="", garde=None):
    """« jeu », « vente », « disparu » ; « bon » ; ou None quand on ne sait pas. La page ouverte va dans `garde`, pour qui veut y lire autre chose."""
    p = urllib.parse.urlsplit(u); base = p.scheme + "://" + p.netloc
    rp = urllib.robotparser.RobotFileParser()
    try: t = prend(base + "/robots.txt", 12)[1]; rp.parse(t.splitlines() if "<html" not in t[:400].lower() else [])
    except Exception: rp.parse([])
    if not rp.can_fetch(UA, u): return None
    time.sleep(1)
    try: t = prend(u)[1]
    except Exception: return "disparu" if disparu(p.hostname or "") else None
    if garde is not None: garde.append(t)
    titre = html.unescape(" ".join(re.findall(r"(?is)<title[^>]*>(.*?)</title>", t)[:1])); x = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", t))))
    a, b = len(JEU.findall(titre)), len(JEU.findall(x[:4000]))
    if (a and b >= 2 or b >= 6) and not re.search(r"viage|casino|^slot$", nom, re.I): return "jeu"
    if VENTE.search(titre + " " + x[:1500]) and len(x) < 6000: return "vente"
    return "bon"


def liens():
    """{ fiche : (nom, lien) } tels que l'app les montrerait aujourd'hui, toutes versions confondues."""
    L = {}
    for nom in sorted(os.listdir(os.path.join(ICI, "socles"))):
        s = json.loads(gzip.open(os.path.join(ICI, "socles", nom)).read())
        for i, v in s["v"].items():
            q = dict(zip(CHAMPS, v[2:])); L[i] = (q["n"], q["w"])
        try: chg = json.load(open(os.path.join(ICI, "fiches", s["le"] + ".json"), encoding="utf-8"))["chg"]
        except Exception: chg = {}
        for i, q in chg.items():
            if q.get("w"): L[i] = (q.get("n") or (L.get(i) or ("",))[0], q["w"])
    for i, x in plus().items():
        if not L.get(i, ("", ""))[1]: L[i] = tuple(x)
    return {i: x for i, x in L.items() if x[1] and re.match(r"https?://", x[1])}


def plus():
    """Les sites qu'OpenStreetMap ne donne pas et que l'app a pris dans Overture Maps (14.3) : { fiche : [nom, lien] }. Les pages Facebook n'y sont pas : elles refusent les robots."""
    try: return json.load(open(os.path.join(ICI, "liens_plus.json"), encoding="utf-8"))
    except Exception: return {}


def lis():
    try: return json.load(open(ETAT, encoding="utf-8"))
    except Exception: return {}


def corrige(chg, socle):
    """Ajoute aux différences de la nuit les liens à retirer ou à ramener à l'accueil, tant qu'OpenStreetMap donne encore le même."""
    n = 0; P = plus(); W = socle.get("w") or {}; B = set(socle.get("b") or [])      # « b » : les lieux que seuls les registres connaissent, depuis la 14.3
    for i, q in lis().items():
        v = socle["v"].get(i)
        if not v and i not in B or q["n"] < 2 or (chg.get(i) or {}).get("w", (dict(zip(CHAMPS, v[2:]))["w"] if v else "") or P.get(i, ("", ""))[1]) != q["u"]: continue
        if W.get(i, q["u"]) != q["u"]: continue      # l'app montre déjà un autre lien, une page Facebook le plus souvent, ou n'en montre plus : ne pas l'effacer
        autre = P.get(i, ("", ""))[1]; chg.setdefault(i, {})["w"] = q.get("r") or (autre if autre != q["u"] else ""); n += 1      # le lien d'OpenStreetMap est mort, Overture en connaît un vivant
    return n


def main():
    L = liens(); seuls = [a for a in sys.argv[1:] if a in L]
    if seuls:
        for i in seuls: print(i, L[i], "→", juge(L[i][1], L[i][0]))
        return
    E = lis(); jour = datetime.date.today().isoformat(); part = datetime.date.today().toordinal() % PARTS
    for i in [i for i, q in E.items() if i not in L or L[i][1] not in (q["u"], q.get("r"))]: del E[i]      # OpenStreetMap a changé le lien : on repart de zéro
    A = [i for i in L if int(hashlib.md5(urllib.parse.urlsplit(L[i][1]).netloc.encode()).hexdigest(), 16) % PARTS == part or (i in E and E[i]["n"] == 1)]
    vus, B = set(), []; combien = collections.Counter(urllib.parse.urlsplit(x[1]).netloc for x in L.values()); P = {}
    for i in A:
        h = urllib.parse.urlsplit(L[i][1]).netloc
        if h not in vus: vus.add(h); B.append(i)
    print(len(B), "sites cette nuit sur", len({urllib.parse.urlsplit(x[1]).netloc for x in L.values()}))
    def un(i):
        g = []
        try:
            m = juge(E[i]["u"] if i in E else L[i][1], L[i][0], g)
            if m == "bon" and g and combien[urllib.parse.urlsplit(L[i][1]).netloc] == 1: P[i] = g[0]      # un seul lieu sur ce site : ses heures sont bien les siennes
            return i, m
        except Exception as x: print(i, type(x).__name__, str(x)[:80]); return i, None
    with ThreadPoolExecutor(6) as ex: R = list(ex.map(un, B))
    for i, m in R:
        if m == "bon" and i in E and not E[i].get("r"): print("revenu :", L[i]); del E[i]
        elif m in ("jeu", "vente", "disparu"):
            q = E.get(i)
            if q and q["d"] == jour: continue
            E[i] = {"u": q["u"] if q else L[i][1], "m": m, "n": (q["n"] if q else 0) + 1, "d": jour}; print(m, E[i]["n"], L[i])
    json.dump(dict(sorted(E.items())), open(ETAT, "w", encoding="utf-8"), ensure_ascii=False, indent=0, separators=(",", ":")); print(sum(q["n"] >= 2 for q in E.values()), "liens retirés,", sum(q["n"] < 2 for q in E.values()), "à revoir")
    import heures; print(len(P), "pages lues,", heures.note(P, jour), "horaires nouveaux ou changés")


if __name__ == "__main__":
    main()

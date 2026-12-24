#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les horaires des musées, tels que leur association les publie (brusselsmuseums.be, 125 musées) -> musees.json, que l'app relit.

    python3 musees.py            # la liste, puis les pages qui n'ont pas été relues depuis trois jours
    python3 musees.py --tout     # toutes les pages
    python3 musees.py --dossier /tmp/pages   # des pages déjà là (essais, sans réseau)

Une page dit la semaine, les jours de fermeture (souvent saisis une fois, avec l'année d'alors) et des exceptions en toutes lettres.
Un jour férié fermé en 2023 l'est chaque année ; une date passée qui n'est pas un jour férié ne dit plus rien.
"""
import argparse
import datetime as dt
import glob
import html as _html
import json
import os
import re
import sys

import bmusees as B

ICI = os.path.dirname(os.path.abspath(__file__))
LISTE = "https://www.brusselsmuseums.be/fr/musees"
FIXES = {(1, 1), (5, 1), (7, 21), (8, 15), (11, 1), (11, 11), (12, 25)}
CHAQUE = FIXES | {(12, 24), (12, 31), (12, 26), (1, 2)}          # fermés « chaque année » même saisis avec une vieille date
MOISF = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def paques(y):
    a, b, c = y % 19, y // 100, y % 100; d, e = b // 4, b % 4; f = (b + 8) // 25; g = (b - f + 1) // 3; h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4; l = (32 + 2 * e + 2 * i - h - k) % 7; m = (a + 11 * h + 22 * l) // 451; n = h + l - 7 * m + 114
    return dt.date(y, n // 31, n % 31 + 1)


def mobile(d): return (d - paques(d.year)).days in (0, 1, 39, 49, 50)


def en_texte(s):
    s = re.sub(r"(?s)<(script|style).*?</\1>", " ", s)
    s = re.sub(r'(?s)<time[^>]*datetime="(\d{4}-\d\d-\d\d)[^"]*"[^>]*>.*?</time>', r" «\1» ", s)
    s = _html.unescape(re.sub(r"<[^>]+>", "\n", s)).replace("\xa0", " ").replace("\u200b", "").replace("−", "-")
    return re.sub(r"[ \t]*\n\s*", "\n", re.sub(r"[ \t]+", " ", s))


def om(a, b):
    """« 2026 Dec 24-2027 Jan 05 », « 2026 Dec 24-25 », « 2026 Dec 24 »"""
    t = "%d %s %02d" % (a.year, B.MOIS[a.month - 1], a.day)
    return t + ("" if a == b else "-%02d" % b.day if (a.year, a.month) == (b.year, b.month) else "-%d %s %02d" % (b.year, B.MOIS[b.month - 1], b.day))


def fermetures(t, auj):
    """« «2025-12-24» – «2025-12-25» » -> (règles d'OpenStreetMap, fermé tous les jours fériés ?)"""
    L = []
    for a, b in re.findall(r"«(\d{4}-\d\d-\d\d)»(?:\s*[–-]\s*«(\d{4}-\d\d-\d\d)»)?", t):
        a = dt.date.fromisoformat(a); b = dt.date.fromisoformat(b) if b else a
        if a <= b and (b - a).days < 200: L.append((a, b))
    jours = {a + dt.timedelta(days=k) for a, b in L for k in range((b - a).days + 1)}
    fer = sum((d.month, d.day) in FIXES for d in jours) >= 5 or sum(mobile(d) for d in jours) >= 2
    out, an = [], set()
    for a, b in L:
        js = [a + dt.timedelta(days=k) for k in range((b - a).days + 1)]
        if b >= auj: out.append(om(a, b) + " off")
        elif all((d.month, d.day) in CHAQUE for d in js): an |= {(d.month, d.day) for d in js}
    if fer: an -= FIXES
    return ["%s %02d off" % (B.MOIS[m - 1], j) for m, j in sorted(an)] + out, fer


def exceptions(t, S, auj):
    """Ce que les phrases de la page changent aux horaires ; ce qu'on ne comprend pas est laissé de côté."""
    r, f = [], {}; t = re.sub(r"\s+", " ", t)
    if re.search(r"(?i)ferm[ée]e?s? d[ée]finitivement", t): f["def"] = 1
    if re.search(r"(?i)ferm[ée]e?s? temporairement|temporairement ferm[ée]|fermeture temporaire|fermera[^.]{0,30} temporairement", t): f["tmp"] = 1
    if re.search(r"(?i)(?:ferm[ée]e?s?|fermeture)\b[^.]{0,40}\bjours? f[ée]ri[ée]s?", t) and not re.search(r"(?i)ouvert[^.]{0,20} jours f[ée]ri", t): r.append("PH off")
    if re.search(r"(?i)ferm[ée]e?s?[^.]{0,20}juillet\s*(?:et|-|&)\s*août", t) or re.search(r"(?i)ferm[ée]e?s?[^.]{0,20}mois de juillet et août", t): r.append("Jul-Aug off")
    m = re.search(r"(?i)ferm[ée][^.]*\ble mois d[e'’] ?(%s)" % "|".join(MOISF), t)
    if m: r.append(B.MOIS[MOISF.index(m[1].lower())] + " off")
    J = r"(\d{1,2})(?:er)?\s*(?:[./-]\s*(\d{1,2})(?:\s*[./-]\s*(\d{4}|\d\d))?|\s(%s)(?:\s(\d{4}))?)" % "|".join(MOISF)
    for x in re.finditer(r"(?i)ferm[ée]e?s?(?: annuellement)? (?:du )?%s\s+(?:au|-)\s+%s" % (J, J), t):
        g = x.groups(); mo = lambda i: int(g[i]) if g[i] else MOISF.index(g[i + 2].lower()) + 1
        ya, yb = g[2] or g[4], g[7] or g[9]
        a, b = B._date(int(g[0]), mo(1), ya, auj), B._date(int(g[5]), mo(6), yb, auj)
        if not ya and not yb and a and b and abs((b - a).days) > 60: r.append("%s %02d-%s %02d off" % (B.MOIS[mo(1) - 1], int(g[0]), B.MOIS[mo(6) - 1], int(g[5]))); continue      # « fermé 01.11 au 05.04 » : chaque hiver
        if a and b and a > b and not ya: a = B._date(int(g[0]), mo(1), str(b.year - (mo(1) > mo(6))), auj)
        if a and b and a <= b and b >= auj and (b - a).days < 200: r.append(om(a, b) + " off")
    D = r"((?:\d{1,2}\.12\s*(?:et|&|,)?\s*)+)"; tot = [(x[3], x[1], x[2]) for x in re.finditer(r"(?i)ferm[ée] à (\d{1,2})[:h](\d\d)? les? " + D, t)]
    tot += [(x[1], x[2], x[3]) for x in re.finditer(r"(?i)ouvert les? " + D + r"jusqu.à (\d{1,2})[:h](\d\d)?", t)] + [(x[1], x[2], x[3]) for x in re.finditer(r"(?i)" + D + r":\s*(?:le|les) mus[ée]es? fermen?t? à (\d{1,2})[:h](\d\d)?", t)]
    for js, h, mi in tot:
        h = int(h) * 60 + int(mi or 0)
        for j in re.findall(r"(\d{1,2})\.12", js):
            d = B._date(int(j), 12, None, auj); p = (S or {}).get(d.weekday()) if d else None
            if p and p[0][0] < h: r.append("%s %s" % (om(d, d), B._hm([(a, min(b, h)) for a, b in p if a < h])))
    if re.search(r"(?i)uniquement (?:accessible )?(?:pendant|durant) (?:l.exposition|les expositions)|en dehors des périodes d.exposition|en période d.exposition", t): f["expo"] = 1
    if re.search(r"(?i)sur (?:r[ée]servation|rendez-vous)", t): f["rdv"] = 1
    return r, f


RANG = {"premier": 1, "1er": 1, "1 er": 1, "deuxième": 2, "troisième": 3, "quatrième": 4, "dernier": -1}
JOURF = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def du_mois(t, S):
    """« Ouvert les premiers dimanches du mois 13:00 - 17:00 », « Ouvert jusqu'à 21:00 le premier et le troisième mercredi du mois » : des règles de semaine, « Su[1] 13:00-17:00 »."""
    t = re.sub(r"\s+", " ", t); out = []; R = r"(premier|1 ?er|deuxième|troisième|quatrième|dernier)s?"; J = r"(%s)s?" % "|".join(JOURF); H = r"(\d{1,2})[:h](\d\d)?"
    rang = lambda x: RANG[x.lower().rstrip("s")]
    for m in re.finditer(r"(?i)(?:ouvert|accessible)[^.]{0,30}? %s %s (?:de chaque|du) mois,? (?:de )?%s ?(?:-|à) ?%s" % (R, J, H, H), t):
        out.append("%s[%d] %s" % (B.OSM[JOURF.index(m[2].lower())], rang(m[1]), B._hm([(int(m[3]) * 60 + int(m[4] or 0), int(m[5]) * 60 + int(m[6] or 0))])))
    for m in re.finditer(r"(?i)ouvert jusqu.à %s (?:le |les |chaque )?%s(?: et (?:le |les )?%s)? %s (?:de chaque|du) mois" % (H, R, R, J), t):
        j = JOURF.index(m[5].lower()); p = (S or {}).get(j)
        if p: out.append(",".join("%s[%d]" % (B.OSM[j], rang(x)) for x in (m[3], m[4]) if x) + " " + B._hm([(p[0][0], int(m[1]) * 60 + int(m[2] or 0))]))
    return out


def lit(h, auj):
    """Une page de musée -> ce que l'app en garde."""
    t = en_texte(h); i = t.find("Retour aux Musées"); t = t[i:] if i >= 0 else t
    m = re.search(r"(?s)<h1[^>]*>(.*?)</h1>", h); r = {"n": re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", m[1]))).replace("\u200b", "").strip() if m else ""}
    a = B.rubrique(t, "Adresse").split("\n")[0].strip()
    if a: r["a"] = a
    hor = B.rubrique(t, "Horaires"); S = B.semaine(hor); S = S and {j: [p for p in l if p[1] > p[0]] for j, l in S.items()}; ex, f = exceptions(B.rubrique(t, "Horaires exceptionnels") + " " + hor, S, auj); clos, fer = fermetures(B.rubrique(t, "Jours de fermeture"), auj)
    g = re.sub(r"\s+", " ", re.split(r"\nEn savoir plus\b", "\n" + B.rubrique(t, "Gratuité"))[0]).strip()
    if re.search(r"(?i)temporairement ferm[ée]|ferm[ée]e? temporairement", B.rubrique(t, "Gratuité")): f["tmp"] = 1
    if f.get("tmp") or f.get("def"): r.update({k: 1 for k in ("def", "tmp") if f.get(k)}); return r
    if S and any(S.values()):
        oh = B.osm(S, [], [], auj).split("; ")
        if re.search(r"(?i)ouvert le premier week-?end de chaque mois", B.rubrique(t, "Horaires exceptionnels")): oh = [re.sub(r"^Sa,Su ", "Sa[1],Su[1] ", x) for x in oh]
        oh += du_mois(B.rubrique(t, "Horaires exceptionnels"), S)
        if fer and "PH off" not in ex: oh.append("PH off")
        r["oh"] = "; ".join(dict.fromkeys(oh + [x for x in ex if x == "PH off"] + clos + [x for x in ex if x != "PH off"]))
        f.pop("rdv", None)
    r.update(f)
    if re.match(r"(?i)toujours|entrée gratuite pour tous|accès libre", g): r["gr"] = 1
    if re.search(r"(?i)premier dimanche", g): r["gd"] = 1          # gratuit le premier dimanche du mois
    if re.search(r"(?i)premier mercredi", g): r["gm"] = 1          # le premier mercredi, l'après-midi
    c = B.rubrique(t, "Accessibilité")
    if "Accessible PMR" in c: r["pmr"] = 2 if "Avec assistance" in c else 1
    if "WC adapté" in c: r["wc"] = 1
    p = B.rubrique(t, "Pass acceptés?")
    if "museumpass" in p.lower(): r["mp"] = 1
    if "Brussels Card" in p: r["bc"] = 1
    return r


def jours_de(z, auj):
    """Les jours que couvre une règle « off » : datée, ou de chaque année (la prochaine fois)."""
    m = re.match(r"(\d{4}) (\w{3}) (\d\d)(?:-(?:(\d{4}) (\w{3}) )?(\d\d))? off$", z)
    if m:
        a = dt.date(int(m[1]), B.MOIS.index(m[2]) + 1, int(m[3])); b = dt.date(int(m[4]), B.MOIS.index(m[5]) + 1, int(m[6])) if m[4] else a.replace(day=int(m[6])) if m[6] else a
        return {a + dt.timedelta(days=k) for k in range((b - a).days + 1)}
    m = re.match(r"(\w{3}) (\d\d) off$", z)
    if m: return {B._date(int(m[2]), B.MOIS.index(m[1]) + 1, None, auj)}
    return {d for y in (auj.year, auj.year + 1) for d in (dt.date(y, *k) for k in FIXES)} if z == "PH off" else set()


def sans_doublon(oh, auj):
    """Une fermeture déjà dite par une autre règle, plus large ou annuelle, n'est pas répétée."""
    x = oh.split("; "); J = [jours_de(z, auj) for z in x]; out = []; tous = set().union(*J); sem = {}
    for z in x:
        m = re.match(r"((?:Mo|Tu|We|Th|Fr|Sa|Su)[^ ]*) (\d\d:.*)$", z)
        if m and "[" not in m[1]:
            for g in m[1].split(","):
                a, _, b = g.partition("-"); sem.update({j: m[2] for j in range(B.OSM.index(a), B.OSM.index(b or a) + 1)})
    for i, z in enumerate(x):
        autres = set().union(*[J[k] for k in range(len(x)) if k != i and J[k] and (len(J[k]) > len(J[i]) or not x[k][:1].isdigit() or k < i)])
        if J[i] and z[:4].isdigit() and J[i] <= autres: continue
        m = re.match(r"(\d{4}) (\w{3}) (\d\d) (\d\d:.*)$", z)          # « le 26 décembre de 14:30 à 17:00 », comme tous les samedis
        if m:
            d = dt.date(int(m[1]), B.MOIS.index(m[2]) + 1, int(m[3]))
            if d not in tous and sem.get(d.weekday()) == m[4] and (d.month, d.day) not in FIXES: continue
        out.append(z)
    return "; ".join(out)


def des_expos(M, auj):
    """Les fiches des expositions sont tenues de plus près que celles des musées : une fermeture que toutes annoncent est celle du musée ; ses horaires exceptionnels aussi, si la semaine est la même."""
    try: C = json.load(open(os.path.join(ICI, "fiches_cache.json"), encoding="utf-8"))
    except Exception: return 0
    par, simple, n = {}, lambda t: re.sub(r"[^a-z0-9]+", " ", t.lower().replace("’", "'")).strip(), 0
    for u, f in C.items():
        t = f.get("tx", "")
        if "brusselsmuseums.be/fr/agenda/" not in u or "\nHoraires\n" not in t: continue
        p, oh = B.periode(t, auj), B.horaires(t, auj)
        if not oh or not p or p[1] < auj or p[0] > auj + dt.timedelta(days=45): continue
        x = oh.split("; "); par.setdefault(simple(B.rubrique(t, "Lieu").replace("\n&\n", " & ").split("\n")[0]), []).append(([r for r in x if not r[:4].isdigit()], {r for r in x if r[:4].isdigit()}))
    for r in M.values():
        l = par.get(simple(r["n"])) if r.get("oh") else None
        if not l: continue
        x = r["oh"].split("; "); sem = [z for z in x if re.match(r"(Mo|Tu|We|Th|Fr|Sa|Su)", z)]
        plus = {z for z in set.intersection(*[d for _, d in l]) if z.endswith(" off")}
        meme = [d for s, d in l if s == sem]
        if meme: plus |= {z for z in set.intersection(*meme) if not z.endswith(" off")}
        jours = lambda z: re.match(r"(\d{4} \w{3} \d\d)", z)[1]
        plus = sorted(z for z in plus if z not in x and not (z.endswith(" off") is False and any(y.startswith(jours(z)) for y in x)))
        if plus:
            oh = sans_doublon("; ".join(x + [z for z in plus if z.endswith(" off")] + [z for z in plus if not z.endswith(" off")]), auj)
            if oh != r["oh"]: r["oh"] = oh; n += 1
    return n


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tout", action="store_true"); ap.add_argument("--dossier"); ap.add_argument("--sortie", default=os.path.join(ICI, "musees.json")); a = ap.parse_args()
    auj = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).date()
    try: M = json.load(open(a.sortie, encoding="utf-8"))["musees"]
    except Exception: M = {}
    avant = len(M)
    if a.dossier:
        for f in sorted(glob.glob(os.path.join(a.dossier, "*.html"))):
            k = os.path.basename(f)[:-5]
            if k.startswith("_") or not os.path.getsize(f): continue
            r = lit(open(f, encoding="utf-8", errors="replace").read(), auj)
            if r["n"]: r["vu"] = auj.isoformat(); M[k] = r
    else:
        from recolte import lire
        c, _, h = lire(LISTE)
        if c != 200: print("::warning::liste des musées : %s" % c); return 0
        slugs = sorted({x.replace("\\", "").split("/")[-1] for x in re.findall(r"https?:\\?/\\?/www\.brusselsmuseums\.be\\?/fr\\?/musees\\?/[a-z0-9-]+", h)})
        if len(slugs) < 60: print("::warning::liste des musées trop courte (%d)" % len(slugs)); return 0
        for k in list(M):
            if k not in slugs: del M[k]
        lus = 0
        for k in slugs:
            if not a.tout and k in M and (auj - dt.date.fromisoformat(M[k]["vu"])).days < 3: continue
            c, _, h = lire(LISTE + "/" + k)
            if c != 200: continue
            r = lit(h, auj)
            if r["n"]: r["vu"] = auj.isoformat(); M[k] = r; lus += 1
        print("%d musées, %d pages relues" % (len(M), lus))
    for r in M.values():                                # ce que les expositions avaient ajouté la veille est recalculé
        if "oh0" in r: r["oh"] = r.pop("oh0")
    garde = {k: r.get("oh") for k, r in M.items()}; n = des_expos(M, auj); print("%d musées précisés par leurs expositions" % n)
    for k, r in M.items():
        if garde[k] and r["oh"] != garde[k]: r["oh0"] = garde[k]
    if len(M) < 0.6 * avant: print("::error::chute de %d à %d musées : on garde le relevé précédent" % (avant, len(M))); return 1
    json.dump({"releve": auj.isoformat(), "source": "brusselsmuseums.be", "musees": dict(sorted(M.items()))}, open(a.sortie, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("%d musées, %d avec des horaires, %.0f ko" % (len(M), sum(1 for r in M.values() if r.get("oh")), os.path.getsize(a.sortie) / 1024)); return 0


if __name__ == "__main__":
    sys.exit(main())

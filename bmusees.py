# -*- coding: utf-8 -*-
"""brusselsmuseums.be, l'association des musées bruxellois : chaque page y est bâtie de la même façon.

« Horaires » (la semaine), « Jours de fermeture » (des dates) et « Horaires exceptionnels » y sont écrits à part. Les lire comme des séances,
c'était annoncer une exposition les jours où la porte est fermée. Ici chaque rubrique est lue pour ce qu'elle dit.
"""
import datetime as dt
import re

J3, OSM = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"], ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
MOIS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_J = r"(?:lun|mar|mer|jeu|ven|sam|dim)\."
_H = r"\d{1,2}:\d\d\s*-\s*\d{1,2}:\d\d"
LIGNE = re.compile(r"(%s(?:\s*(?:,|&|-|et)\s*%s)*)\s*(.*?)(?=\s*%s|$)" % (_J, _J, _J), re.S)
RUBRIQUES = r"(?:Horaires|Jours de fermeture|Horaires exceptionnels|Dates?|Accessibilité|Adresse|Itinéraire|Gratuité|Pass acceptés?|En ce moment|Informations pratiques|Site web|Tarifs?|Musées|Lieu|Partager cet article|Brussels Museums|\+125)"


def rubrique(t, nom):
    """Le texte d'une rubrique, jusqu'à la suivante."""
    m = re.search(r"(?:^|\n)%s\n(.*?)(?=\n%s(?:\n|$)|$)" % (nom, RUBRIQUES), t, re.S)
    return m.group(1).strip() if m else ""


def _jours(t):
    """« lun. & mar. », « mer. - dim. », « mar., mer., ven., sam. & dim. » -> {0, 1}…"""
    out, l = set(), re.findall(r"(lun|mar|mer|jeu|ven|sam|dim)\.|(-)", t)
    k, suite = None, False
    for j, tiret in l:
        if tiret: suite = True; continue
        n = J3.index(j)
        if suite and k is not None: out |= {(k + i) % 7 for i in range((n - k) % 7 + 1)}
        out.add(n); k, suite = n, False
    return out


def _plages(t):
    out = []
    for a in re.findall(_H, t):
        x = [int(z) for z in re.findall(r"\d+", a)]; d, f = x[0] * 60 + x[1], x[2] * 60 + x[3]
        if f == 1439 or f == 0: f = 1440
        if d < 1440 and f != d: out.append((d, f))
    return out


def _date(j, m, a, auj):
    """Une date sans année : la plus proche à venir, à deux mois près dans le passé."""
    if a: a = int(a) + (2000 if int(a) < 100 else 0)
    try:
        if a: return dt.date(a, m, j)
        for y in (auj.year - 1, auj.year, auj.year + 1):
            d = dt.date(y, m, j)
            if -60 <= (d - auj).days <= 300: return d
    except ValueError: pass
    return None


def semaine(t):
    """{jour: [plages]} ; un jour « fermé » ou « sur rendez-vous » a une liste vide. None quand rien n'est lisible."""
    t = re.sub(r"\s+", " ", t.replace("\xa0", " ")); S = {}
    for m in LIGNE.finditer(t):
        q = m.group(2); p = _plages(q)
        if not p and not re.search(r"(?i)ferm|r[ée]serv|rendez|rdv|demande|groupe|sauf", q): continue
        for j in _jours(m.group(1)): S[j] = p
    return S or None


def clos(t, auj):
    return sorted({d for d in (_date(int(j), int(m), a, auj) for j, m, a in re.findall(r"(?<![\d.])(\d{1,2})\.(\d{1,2})(?:\.(20\d\d|\d\d))?(?![\d:])", t)) if d})


def seances(t, auj):
    """« ven.-25.12.2026 / 09:00 / - / 11:30 » -> [(date, début, fin)]. L'heure d'ouverture des portes est laissée de côté."""
    t = re.sub(r"\(\s*ouverture des portes\s*:?\s*\d{1,2}:\d\d\s*\)", " ", re.sub(r"\s+", " ", t)); out = []
    for m in re.finditer(r"%s\s*-?\s*(\d{1,2})\.(\d{1,2})\.(\d{4}|\d\d)\s*(?:(\d{1,2}):(\d\d))?(?:\s*-\s*(\d{1,2}):(\d\d))?" % _J, t):
        d = _date(int(m[1]), int(m[2]), m[3], auj)
        if d: out.append((d, int(m[4]) * 60 + int(m[5]) if m[4] else None, int(m[6]) * 60 + int(m[7]) if m[6] else None))
    return out


def _hm(p): return ",".join("%02d:%02d-%02d:%02d" % (a // 60, a % 60, b // 60, b % 60) for a, b in p)


def osm(S, fer, exc, auj):
    """La semaine, les jours de fermeture et les horaires exceptionnels à venir, dans l'écriture d'OpenStreetMap que l'app sait lire."""
    if S is None: return ""
    par = {}
    for j in range(7): par.setdefault(_hm(S.get(j, [])), []).append(j)
    out = []
    for h, js in par.items():
        if not h: continue
        g, k = [], 0
        while k < len(js):
            n = k
            while n + 1 < len(js) and js[n + 1] == js[n] + 1: n += 1
            g.append(OSM[js[k]] if n == k else OSM[js[k]] + ("," if n == k + 1 else "-") + OSM[js[n]]); k = n + 1
        out.append((min(js), ",".join(g) + " " + h))
    out = [x for _, x in sorted(out)] or ["off"]
    ex = {}
    for d, a, b in exc:
        if a is not None and b is not None and d >= auj: ex.setdefault(d, []).append((a, b if b > a else b + 1440 if b else 1440))
    fer = sorted({d for d in fer if d >= auj and d not in ex}); k = 0
    while k < len(fer):                                       # « 2026 Dec 24-2027 Jan 05 off »
        n = k
        while n + 1 < len(fer) and (fer[n + 1] - fer[n]).days == 1: n += 1
        a, b = fer[k], fer[n]; ja = "%d %s %02d" % (a.year, MOIS[a.month - 1], a.day)
        out.append(ja + ("" if a == b else "-%02d" % b.day if (a.year, a.month) == (b.year, b.month) else "-%d %s %02d" % (b.year, MOIS[b.month - 1], b.day)) + " off"); k = n + 1
    for d, p in sorted(ex.items()): out.append("%d %s %02d %s" % (d.year, MOIS[d.month - 1], d.day, _hm(sorted(p))))
    return "; ".join(out)


def horaires(t, auj):
    """La chaîne d'horaires d'une page, ou « » quand elle n'en donne pas."""
    S = semaine(rubrique(t, "Horaires"))
    return osm(S, clos(rubrique(t, "Jours de fermeture"), auj), seances(rubrique(t, "Horaires exceptionnels"), auj), auj)


def debut(oh):
    """La première heure d'ouverture d'une chaîne, en minutes."""
    m = re.search(r"(\d\d):(\d\d)-", oh); return int(m[1]) * 60 + int(m[2]) if m else None


def periode(t, auj):
    """« 12.12.26 / — / 07.02.27 » en tête de fiche : (début, fin). Le premier perd son année quand c'est la même."""
    m = re.match(r"\s*Retour aux Agenda\s+(\d{1,2})\.(\d{1,2})(?:\.(\d\d))?\s+—\s+(\d{1,2})\.(\d{1,2})\.(\d\d)\b", t)
    if not m: return None
    b = _date(int(m[4]), int(m[5]), m[6], auj); a = _date(int(m[1]), int(m[2]), m[3] or m[6], auj)
    return (a, b) if a and b and a <= b else None

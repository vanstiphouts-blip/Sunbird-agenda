# -*- coding: utf-8 -*-
"""Situer une adresse bruxelloise sans rien demander à personne : les points d'adresse d'UrbIS (Paradigm, CC-BY 4.0)."""
import gzip
import json
import math
import os
import re
import unicodedata

_D = None
TYPES = r"(?:rue|avenue|av\.?|boulevard|bd\.?|bld\.?|chauss[ée]e|ch\.|place|square|quai|galerie|parvis|all[ée]e|clos|dr[èe]ve|impasse|cours|esplanade|petite rue|vieux march[ée]|montagne|mont|porte|passage|sentier|chemin|parc|rond-point|cit[ée]|jardin|[a-zà-ÿ'’-]+(?:straat|laan|plein|steenweg|kaai|dreef|weg|markt|lei|square))"
ADR = re.compile(r"(?i)(?<![a-zà-ÿ])((?:" + TYPES + r")[^\n,;()|0-9]{0,48}?)[\s,]+(?:n[°o]\s*)?(\d{1,4})\s?(?:[a-z](?![a-zà-ÿ]))?(?:\s?[-/]\s?\d+)?(?:[\s,\n–-]*(?:B-?)?\s*(1[0-2][0-9]0))?(?![\d])")


def _n(t):
    return re.sub(r"[^a-z0-9]+", " ", "".join(x for x in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(x))).strip()


def _charge():
    global _D
    if _D is None: _D = json.loads(gzip.decompress(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "adresses.json.gz"), "rb").read()))
    return _D


def lambert(x, y):
    """Lambert belge 1972 -> WGS84 (formules de l'IGN, à un mètre près sur la Région)."""
    n_, F, th, xf, yf = 0.7716421928, 1.8132976, 0.00014204313635987700, 150000.013, 5400088.438
    a, e = 6378388.0, math.sqrt(0.006722670062316645)
    dx, dy = x - xf, yf - y
    r = math.copysign(math.hypot(dx, dy), n_); t = (r / (a * F)) ** (1 / n_)
    lo = (math.atan2(dx, dy) + th) / n_ + 0.07604294
    la = math.pi / 2 - 2 * math.atan(t)
    for _ in range(9): la = math.pi / 2 - 2 * math.atan(t * ((1 - e * math.sin(la)) / (1 + e * math.sin(la))) ** (e / 2))
    # Hayford -> WGS84
    N = a / math.sqrt(1 - (e * math.sin(la)) ** 2)
    X, Y, Z = N * math.cos(la) * math.cos(lo), N * math.cos(la) * math.sin(lo), N * (1 - e * e) * math.sin(la)
    s = math.pi / 648000; rx, ry, rz, k = -0.336570 * s, 0.456955 * s, -1.842183 * s, 1 - 1.2747e-6
    rx, ry, rz = 0.336570 * s, -0.456955 * s, 1.842183 * s
    X2 = -106.8686 + k * (X - rz * Y + ry * Z); Y2 = 52.2978 + k * (rz * X + Y - rx * Z); Z2 = -103.7239 + k * (-ry * X + rx * Y + Z)
    A, E2 = 6378137.0, 0.00669437999014; p = math.hypot(X2, Y2); la = math.atan2(Z2, p * (1 - E2))
    for _ in range(6): la = math.atan2(Z2 + E2 * A / math.sqrt(1 - E2 * math.sin(la) ** 2) * math.sin(la), p)
    return round(math.degrees(la), 6), round(math.degrees(math.atan2(Y2, X2)), 6)


ABREGE = {"av": "avenue", "ave": "avenue", "bd": "boulevard", "bld": "boulevard", "blvd": "boulevard", "boul": "boulevard", "ch": "chaussee", "chee": "chaussee", "chauss": "chaussee", "pl": "place", "sq": "square", "r": "rue", "st": "saint", "ste": "sainte", "dr": "docteur", "gen": "general",
          "col": "colonel", "cap": "capitaine", "lt": "lieutenant", "prof": "professeur", "mgr": "monseigneur", "anc": "anciens", "2me": "deuxieme", "2e": "deuxieme", "2eme": "deuxieme", "1er": "premier", "1ere": "premiere"}
LIENS = {"de", "du", "des", "d", "la", "le", "les", "l", "et", "a", "au", "aux"}


def _memes(q, s):
    """« av h conscience » et « avenue henri conscience » : une initiale ou un début de mot vaut le mot, les petits mots se sautent, le dernier mot doit y être en entier."""
    i = j = 0
    while i < len(q) and j < len(s):
        a, b = ABREGE.get(q[i], q[i]) if i == 0 or q[i] in ("st", "ste", "dr", "gen", "col", "cap", "lt", "prof", "mgr", "anc", "2me", "2e", "2eme", "1er", "1ere") else q[i], s[j]
        if a == b or (0 < i < len(q) - 1 and len(a) <= 4 and a not in LIENS and b.startswith(a)): i += 1; j += 1
        elif b in LIENS: j += 1
        elif a in LIENS: i += 1
        else: return False
    return i == len(q) and j == len(s)


def _abrege(r, noms):
    """La seule rue de la commune que ce nom abrégé peut désigner ; rien s'il y en a deux."""
    q = r.split()
    if len(q) < 2: return None
    l = [k for k in noms if _memes(q, k.split())]
    return l[0] if len(l) == 1 else None


def situe(rue, num, cp=None):
    D = _charge(); r = _n(rue).replace("gryzon", "gryson"); num = int(num)      # l'avenue Emile Gryson, souvent mal orthographiée
    r = re.sub(r"^av ", "avenue ", re.sub(r"^(?:bd|bld) ", "boulevard ", re.sub(r"^(?:ch|chee) ", "chaussee ", re.sub(r"^pl ", "place ", r))))
    trouves = []
    for z in ([cp] if cp and cp in D["r"] else D["r"]):
        k = r if r in D["r"][z] else D["nl"].get(z, {}).get(r)
        if not k and cp: k = _abrege(r, D["r"][z])
        if k and k in D["r"][z]: trouves.append((z, k))
    if not trouves and cp: return situe(rue, num)
    if len(trouves) != 1: return None                 # inconnue, ou plusieurs communes en ont une : on ne devine pas
    f = D["r"][trouves[0][0]][trouves[0][1]]; av = ap = None
    for i in range(0, len(f), 3):
        if f[i] <= num: av = f[i:i + 3]
        if f[i] >= num: ap = f[i:i + 3]; break
    if av is None or ap is None:
        b = av or ap
        if abs(b[0] - num) > 25: return None
        x, y = b[1], b[2]
    elif av[0] == ap[0]: x, y = av[1], av[2]
    else: t = (num - av[0]) / (ap[0] - av[0]); x, y = av[1] + (ap[1] - av[1]) * t, av[2] + (ap[2] - av[2]) * t
    return lambert(x + 140000, y + 160000)


def cherche(texte):
    """La première adresse de la Région lisible dans un texte : (lat, lon, « rue X 12 »)."""
    for m in ADR.finditer(texte):
        nom = m.group(1).strip(); g = situe(nom, m.group(2), m.group(3))
        if not g:                                  # « Antoine Dansaertstraat » : en néerlandais le prénom vient devant
            av = re.findall(r"[A-ZÀ-Ý][\w'’.-]*", texte[max(0, m.start() - 40):m.start()].split("\n")[-1])
            for k in range(1, min(3, len(av)) + 1):
                nom = " ".join(av[-k:]) + " " + m.group(1).strip(); g = situe(nom, m.group(2), m.group(3))
                if g: break
        if g: return g[0], g[1], re.sub(r"\s+", " ", nom).strip() + " " + m.group(2) + (", " + m.group(3) if m.group(3) else "")
    return None


if __name__ == "__main__":
    for t in ("Av. H. Conscience 172, 1140", "Pl. de la Vieille Halle aux Blés 39, 1000", "Rue G.J. Martin 29, 1200", "Chée de Roodebeek 260, 1200", "Av. des Anc. Combattants 350, 1140", "Avenue Van Volxem 354, 1190 Forest", "Adresse\nRue Ravenstein 23\n1000 Bruxelles", "Antoine Dansaertstraat 12, 1000 Brussel", "Place Eugène Flagey 18", "rue Neuve 1", "Rue Royale 236, 1210"):
        print(t.replace("\n", " / "), "->", cherche(t))

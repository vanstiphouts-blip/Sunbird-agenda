# -*- coding: utf-8 -*-
"""Lire des dates et des heures dans le texte d'une page, en français, néerlandais ou anglais.

Chaque salle écrit les siennes à sa façon : « 13.05 > 12.06.2027 », « Thu. 03.12 · 20:30 »,
« du 20 au 24 octobre 2026 », « 9 → 20 févr. », « MA 26 20:30 » sous un titre « JANVIER ».
On ne retient que ce qui se lit sans ambiguïté ; une année absente est déduite du jour de la
semaine quand il est donné, sinon c'est l'occurrence la plus proche.
"""
import datetime as dt
import re
import unicodedata

MOIS = {}
for i, noms in enumerate((
        "janvier janv jan january januari", "fevrier fevr fev feb february februari", "mars mar march maart mrt",
        "avril avr apr april", "mai may mei", "juin jun june juni", "juillet juil jul july juli",
        "aout aug august augustus", "septembre sept sep september", "octobre oct october oktober okt",
        "novembre nov november", "decembre dec december"), 1):
    for n in noms.split():
        MOIS[n] = i
JOURS = {}
for i, noms in enumerate((
        "lundi lun lu monday mon maandag maa ma2", "mardi mar2 ma tuesday tue tues dinsdag din di2",
        "mercredi mer me wednesday wed woensdag woe wo", "jeudi jeu je thursday thu thur thurs donderdag don do",
        "vendredi ven ve friday fri vrijdag vri vr", "samedi sam sa saturday sat zaterdag zat za",
        "dimanche dim di sunday sun zondag zon zo")):
    for n in noms.split():
        if not n.endswith("2"):
            JOURS[n] = i
_M = "|".join(sorted(MOIS, key=len, reverse=True))
_J = "|".join(sorted(JOURS, key=len, reverse=True))
S = r"[\s,.]*"                                    # entre deux morceaux d'une date : blancs, retours à la ligne, point
W = r"(?:(?<![a-z])(?P<j%s>" + _J + r")(?![a-z])" + S + r")?"
D = r"(?P<d%s>[0-3]?\d)(?:er|re|e|st|nd|rd|th|ste|de)?(?![\d:h])"
MO = r"(?P<m%s>" + _M + r")(?![a-z])"
MN = r"(?P<n%s>0?[1-9]|1[0-2])"
Y = r"(?P<y%s>20[2-3]\d)(?!\d)"
Yc = r"(?P<y%s>20[2-3]\d(?!\d)|[2-3]\d(?![\d:h./€]))"
A = r"\s*(?:-|–|—|→|>|›|➔|➝|⟶|to|au|until|till|jusqu'au|tot(?: en met)?|t/m|et|&|en|and)\s*"


def _n(p, k):
    return p.replace("%s", k)


def sans_accent(t):
    """Même longueur que l'original : les positions restent valables."""
    out = []
    for c in t:
        d = unicodedata.normalize("NFD", c)
        b = d[0] if d and not unicodedata.combining(d[0]) else c
        b = b.lower()
        out.append(b if len(b) == 1 else c)
    return "".join(out).replace("’", "'").replace("\u00a0", " ")


_AV = r"(?<![\d./:-])"
MOTIFS = [
    # plages, mois en lettres : « du 20 au 24 octobre 2026 », « 13 dec 2026 — 07 mar 2027 », « jan 23 – 24, 2027 »
    ("p", re.compile(_AV + _n(W, "1") + _n(D, "1") + S + "(?:" + _n(MO, "1") + S + ")?(?:" + _n(Y, "1") + ")?" + A + _n(W, "2") + _n(D, "2") + S + _n(MO, "2") + "(?:" + S + _n(Y, "2") + ")?")),
    ("p", re.compile(r"(?<![a-z])" + _n(MO, "1") + S + _n(D, "1") + r"(?![./]\d)" + A + "(?:" + _n(MO, "2") + S + ")?" + _n(D, "2") + "(?:" + S + _n(Y, "2") + ")?")),
    # plages en chiffres : « 13.05 > 12.06.2027 », « 12 – 30.10.2021 », « 19—20.01.2027 »
    ("p", re.compile(_AV + _n(W, "1") + _n(D, "1") + r"(?:[./]" + _n(MN, "1") + r"(?:[./]" + _n(Yc, "1") + r")?)?\.?" + A + _n(W, "2") + _n(D, "2") + r"[./]" + _n(MN, "2") + r"(?:[./]" + _n(Yc, "2") + r")?(?![\d])")),
    # dates seules
    ("s", re.compile(r"(?<!\d)(?P<y1>20[2-3]\d)-(?P<n1>0[1-9]|1[0-2])-(?P<d1>[0-3]\d)(?!\d)")),
    ("s", re.compile(_AV + _n(W, "1") + _n(D, "1") + S + _n(MO, "1") + "(?:" + S + _n(Y, "1") + ")?")),
    ("s", re.compile(_n(W, "1") + r"(?<![a-z])" + _n(MO, "1") + S + _n(D, "1") + r"(?!\s?[./]\s?\d)" + "(?:" + S + _n(Y, "1") + ")?(?![a-z])")),
    ("s", re.compile(_AV + _n(W, "1") + _n(D, "1") + r"(?P<sep>[./-])" + _n(MN, "1") + r"(?P=sep)" + _n(Yc, "1"))),
    ("s", re.compile(_AV + r"(?<![a-z])(?P<j1>" + _J + r")(?![a-z])" + S + _n(D, "1") + r"[./]" + _n(MN, "1") + r"(?![\d.,/]*\d)")),
    ("s", re.compile(r"(?<![\d./:,€-])(?P<d1>[1-9])/(?P<n1>0[1-9]|1[0-2])(?=\s*[:\n•–-]\s*\d{1,2}\s?[h:u])")),
    ("s", re.compile(r"(?<![\d./:,€-])(?<!€ )(?P<d1>[0-3]\d)[./](?P<n1>0[1-9]|1[0-2])(?![\d.,/%:]*\d)(?!\s*(?:€|eur|km|m\b|%|ans))")),
]
# « les 1, 2, 7, 8 et 9 avril », « ma 22, me 23, ma 29 et me 30 décembre » : autant de dates
_ET = r"\s*(?:,\s*(?:et|en|and)?|et|&|en|and|\+)\s*(?:les?\s+)?"
_UN = r"(?:(?:" + _J + r"|mar)\.?\s*)?[0-3]?\d(?:er)?(?![\d:h€])"
LISTE = re.compile(r"(?<![\dh./:,€-])(?P<l>" + _UN + "(?:" + _ET + _UN + r"){1,30})\s+(?P<m1>" + _M + r")(?![a-z])\.?(?:\s*" + Y.replace("%s", "1") + ")?")
CHAINE = re.compile(r"\s*(?:,\s*(?:et|en|and)?|et|&|en|and|puis|\+)\s*(?:les?\s+|du\s+)?")      # « les 30, 31 mars et les 1, 2 avril à 20h » : la même heure
HEURE = re.compile(r"(?<![\d.,:/€-])(?P<h>[01]?\d|2[0-3])\s?(?:(?P<s>[h:u])(?:[ \t]?(?P<m>[0-5]\d)(?!\s?(?:€|eur\b|min)))?(?!\d)(?:\s?(?P<ap>am|pm|a\.m|p\.m))?|(?P<ap2>am|pm)(?![a-z]))(?![a-z]{2}|z)")
HEUREP = re.compile(r"(?<![\d.,:/€-])(?P<h>1?\d|2[0-3])\.(?P<m>[0-5]\d)\s?(?P<ap>am|pm)?(?![\d./])")
PORTES = re.compile(r"(porte|door|deur|ouverture|accueil|onthaal|opening|bar des|billetterie|box ?office|caisse|foyer|restaurant|introduction|inleiding|avant[- ]propos|rencontre|liste d'attente|expo)[^\n\d]{0,24}$")
JUSQUE = re.compile(r"(?:jusqu'?\s?(?:au|a)|until|till|through|t/m|tot(?: en met)?|thru|prolonge\w* (?:jusqu'au|au))\s*(?:le\s*)?(?:(?:" + _J + r")\.?\s*)?$")
FINS = re.compile(r"^\s*(?:-|–|—|→|>|a|au|to|tot|until|jusqu'a)\s*$")


# « Fermé le 25 décembre et le 1er janvier », « sauf le 12 mars », « Le 1er mai : fermé » : ces dates-là disent quand il n'y a rien
_DATEMOTS = r"(?:[ \t,;:&+/'-]|\b(?:le|les|l|la|du|au|aux|de|des|d|et|en|ou|and|the|on|op|van|tot|t/m|to|from|a|at|om|jours?|feries?|public|holidays?|feestdag(?:en)?|exceptionnel(?:le)?(?:ment)?|aussi|egalement|inclus|compris|y)\b|(?<![a-z])(?:" + _J + r")s?(?![a-z])|(?<![a-z])(?:" + _M + r")(?![a-z])|\b20[2-3]\d\b|\b[0-3]?\d[./][01]?\d(?:[./]\d{2,4})?\b|\b\d{1,2}(?:er|e|st|nd|rd|th)?\b(?:\s?[h:u]\s?(?:\d{2})?)?|\b\d{1,2}[h:u]\d{0,2}\b)"
FERMES = re.compile(r"(?<![a-z])(?:ferme(?:s|e|es|ture|tures)?|gesloten|closed|sauf|excepte|except|hormis|a l'exception|behalve|uitgezonderd|no (?:show|performance)s?|geen voorstelling(?:en)?|pas de (?:representation|seance|visite|concert|spectacle)s?)(?![a-z])" + _DATEMOTS + r"+")
FERMEA = re.compile(r"(?:(?<=\n)|(?<=[.;] )|^)" + _DATEMOTS + r"{3,}(?:ferme(?:s|e|es|ture)?|gesloten|closed)(?=\s*(?:$|[.;)\n]))")


# « Tickets en vente à partir du vendredi 27 mars à 10h » : l'heure de la vente n'est pas celle du concert
VENTES = re.compile(r"(?<![a-z])(?:(?:les |de |vos )?(?:tickets?|billets?|places?|kaarten|abonnements?|reservations?|inscriptions?)\b[^.\n]{0,50}?\b(?:en vente|mis(?:es|e)? en vente|disponibles?|te koop|verkrijgbaar|on sale|available|ouvert(?:es|e|s)?|ouvrent|ouvriront|seront)\b"
                    r"|mise en vente|(?:ouverture|lancement|debut) (?:de la |des )?(?:billetterie|vente|preventes?|reservations?|inscriptions?)|pre-?ventes?|pre-?sales?|general (?:on ?)?sale|(?:ticket|voor|start)verkoop|(?:tickets?|kaarten) vanaf|on sale (?:from|now)|en vente (?:a partir|des|depuis|le)|(?:inscription|candidatures?|dossier|reponse)s? (?:avant|jusqu'au|pour) le)"
                    r"[^\n]{0,130}?(?=\n|\. |\.$|$|! )")


# « 24 & 31 décembre : le musée passe à l'heure des fêtes ! Ouvert de 12h à 16h » : les heures de la maison, pas une séance
FETES = re.compile(r"[^\n]*\b(?:heures? des fetes|horaires? (?:special|speciaux|exceptionnel|exceptionnels|de fin d'annee|des fetes|de fetes?|reduits?|adaptes?|modifies?)|(?:le musee|la maison|la billetterie|nos bureaux|le theatre|l'accueil) (?:passe|passera|sera ouverte?|est ouverte?|ouvre|ferme|fermera|sera fermee?|est fermee?)|derniere entree|aangepaste (?:uren|openingsuren)|openingsuren|tijdens de feestdagen|holiday (?:opening )?hours|special opening hours)\b[^\n]*")


def sans_fermetures(t):
    """Efface les jours de fermeture, les heures d'ouverture des fêtes et les dates de mise en vente sans déplacer le reste du texte."""
    t = FETES.sub(lambda m: re.sub(r"\d", " ", m.group(0)) if len(m.group(0)) < 260 else m.group(0), t)
    for rx in (FERMES, FERMEA, VENTES): t = rx.sub(lambda m: re.sub(r"\d", " ", m.group(0)), t)
    return t


PASSEE = re.compile(r"[\s,.]{0,3}(?:1[89]\d\d|20[01]\d|202[0-4])(?!\d)")      # « née le 8 mars 2019 »


def heures(z):
    """Les heures d'un morceau de texte : [(position, minutes, est une ouverture de portes, est une fin)]."""
    out, prec = [], None
    for m in HEURE.finditer(z):
        if m.group("s") == ":" and m.group("m") is None:
            continue
        h, mi = int(m.group("h")), int(m.group("m") or 0)
        ap = (m.group("ap") or m.group("ap2") or "").replace(".", "")
        if ap == "pm" and h < 12: h += 12
        if ap == "am" and h == 12: h = 0
        av = z[max(0, m.start() - 34):m.start()]
        fin = prec is not None and bool(FINS.match(z[prec:m.start()]))
        out.append((m.start(), h * 60 + mi, bool(PORTES.search(av)), fin))
        prec = m.end()
    return out


def annee(j, m, d, auj, y=None):
    """L'année d'une date qui n'en porte pas."""
    if y:
        y = int(y); y = y + 2000 if y < 100 else y
        try: return dt.date(y, m, d)
        except ValueError: return None
    c = []
    for a in (auj.year - 1, auj.year, auj.year + 1):
        try: c.append(dt.date(a, m, d))
        except ValueError: pass
    if j is not None:
        k = [x for x in c if x.weekday() == j]
        if k: c = k
        elif c: return None                       # le jour de la semaine ne colle à aucune année proche : on ne devine pas
    c = [x for x in c if -75 <= (x - auj).days <= 330]
    return min(c, key=lambda x: abs((x - auj).days - 30)) if c else None


def _g(m, k):
    try: return m.group(k)
    except IndexError: return None


def dates(texte, auj):
    """[(début, fin de l'écriture, date de début, date de fin ou None)] dans l'ordre du texte."""
    t = sans_fermetures(re.sub(r"(?<=20[2-3]\d) 00:00(?=\s*(?:>|-|–|→|au|to|tot|\n|$))", "      ", re.sub(r"(?<=[a-z])\.-(?=\d)", ". ", sans_accent(texte)))); pris = [False] * len(t); out = []      # « sam.-06.02.2027 »
    for m in LISTE.finditer(t):
        a, b = m.span(); mo = MOIS[m.group("m1")]
        if any(pris[a:b]) or PASSEE.match(t, b) and not m.group("y1"): continue
        J = [({"mar": 1}.get(k.group(1), JOURS.get(k.group(1) or "")), int(k.group(2))) for k in re.finditer(r"(?:(" + _J + r"|mar)\.?\s*)?([0-3]?\d)", m.group("l"))]
        if len(J) < 2 or any(not 1 <= d <= 31 for _, d in J) or any(J[i][1] >= J[i + 1][1] for i in range(len(J) - 1)): continue
        L_ = [annee(j, mo, d, auj, m.group("y1")) for j, d in J]
        if any(x is None for x in L_): continue
        out += [(a, b, d, None) for d in L_]
        for i in range(a, b): pris[i] = True
    for genre, rx in MOTIFS:
        for m in rx.finditer(t):
            a, b = m.span()
            if any(pris[a:b]): continue
            if not _g(m, "y1") and not _g(m, "y2") and PASSEE.match(t, b):
                for i in range(a, b): pris[i] = True
                continue
            def un(k, repli=None):
                d = _g(m, "d" + k)
                if d is None: return None
                mo = MOIS.get(_g(m, "m" + k) or "") or (int(_g(m, "n" + k)) if _g(m, "n" + k) else None)
                j = JOURS.get(_g(m, "j" + k) or "")
                y = _g(m, "y" + k)
                if repli: mo = mo or repli[0]; y = y or repli[1]
                d = int(d)
                if not mo or not 1 <= d <= 31: return None
                return annee(j, mo, d, auj, y)
            if genre == "p":
                mo2 = MOIS.get(_g(m, "m2") or "") or (int(_g(m, "n2")) if _g(m, "n2") else None)
                mo1 = MOIS.get(_g(m, "m1") or "") or (int(_g(m, "n1")) if _g(m, "n1") else None)
                if mo2 is None: mo2 = mo1
                y2 = _g(m, "y2")
                f = un("2", (mo2, y2))
                if not f: continue
                y1 = _g(m, "y1"); dd = int(_g(m, "d1")); mo1 = mo1 or f.month
                if y1: y1 = int(y1) + (2000 if int(y1) < 100 else 0)
                else: y1 = f.year if (mo1, dd) <= (f.month, f.day) else f.year - 1
                try: d = dt.date(y1, mo1, dd)
                except ValueError: continue
                if d > f or (f - d).days > 1500:     # « 24.12.2026 – 11.12.2021 » : une date vide que le site remplit seul
                    for i in range(a, b): pris[i] = True
                    continue
                # « 12 et 13 mars » : deux dates, pas une plage
                deux = re.search(r"(?:\bet\b|&|\ben\b|\band\b)", t[m.end("d1"):m.start("d2")])
                if deux and (f - d).days > 1:
                    out += [(a, b, d, None), (a, b, f, None)]
                else: out.append((a, b, d, f))
            else:
                d = un("1")
                if not d: continue
                if JUSQUE.search(t[max(0, a - 34):a]): out.append((a, b, min(d, auj), d))
                else: out.append((a, b, d, None))
            for i in range(a, b): pris[i] = True
    # « JANVIER » seul sur sa ligne, puis « MA 26 20:30 » : le mois vaut pour ce qui suit
    for m in re.finditer(r"(?:^|\n)\s*(" + _M + r")\.?\s*(20[2-3]\d)?\s*(?=\n)", t):
        if any(pris[m.start(1):m.end(1)]): continue
        zone_fin = re.search(r"\n\s*(?:" + _M + r")\.?\s*(?:20[2-3]\d)?\s*\n", t[m.end():])
        z1 = m.end() + (zone_fin.start() if zone_fin else 420); z1 = min(z1, m.end() + 900)
        for k in re.finditer(r"(?:^|\n)\s*(" + _J + r")\.?[\s\n]*([0-3]?\d)(?![\d:h./€])", t[m.end():z1]):
            a, b = m.end() + k.start(1), m.end() + k.end(2)
            if any(pris[a:b]) or not 1 <= int(k.group(2)) <= 31: continue
            d = annee(JOURS[k.group(1)], MOIS[m.group(1)], int(k.group(2)), auj, m.group(2))
            if d:
                out.append((a, b, d, None))
                for i in range(a, b): pris[i] = True
    out.sort(key=lambda x: (x[0], x[2]))
    return out


SCOL = re.compile(r"^\W*(?:(?:repr[ée]sentations?|s[ée]ances?|matin[ée]es?|en|pour les|voorstellingen?)\s+)?(?:scolaires?|schoolvoorstelling(?:en)?|schools?|[ée]coles?|en scolaire)\b", re.I)
PUBL = re.compile(r"^\W*(?:(?:repr[ée]sentations?|s[ée]ances?)\s+)?(?:tou[st]\w* publics?|publiques?|grand public|en famille|familles?|vrije voorstelling(?:en)?|familievoorstelling(?:en)?|public performances?)\b", re.I)
SCOLP = re.compile(r"(?:^|[^a-z])(?:scolaires?|schoolvoorstelling|school performance|schools? only)(?![a-z])")


_ANNEE = re.compile(r"\b(\d{1,2})(?:er|e|st|nd|rd|th)?\.?\s+(%s)\b\.?,?\s*(20\d\d|['’]\d\d)(?!\d)|(?<![\d.,/])(\d{1,2})\s?([./-])\s?(\d{1,2})\s?\5\s?(20\d\d|\d\d)(?![\d./-]| ?h(?:\d|\b))" % _M)


def datees(texte):
    """Les dates écrites en entier, année comprise : « 29 décembre 2024 », « 29 août'27 », « 22.02.27 »."""
    out = []
    for m in _ANNEE.finditer(sans_accent(texte)):
        j, mo, a = (m.group(1), MOIS[m.group(2)], m.group(3)) if m.group(1) else (m.group(4), int(m.group(6)), m.group(7))
        a = int(re.sub(r"\D", "", a)); a += 2000 if a < 100 else 0
        try: out.append(dt.date(a, int(mo), int(j)))
        except ValueError: pass
    return out


_FIN = r"(\d{1,2})(?:er|e|st|nd|rd|th)?\.?\s*(%s)\b\.?,?\s*(20\d\d|['’]\s?\d\d)(?!\d)" % _M
_DEB = r"(?:(maintenant|en ce moment|now|today|nu|heden)|(?:(?:%s)\.?\s+)?(\d{1,2})(?:er|e|st|nd|rd|th)?\.?\s*(?:(%s)\b\.?,?\s*(20\d\d|['’]\s?\d\d)?)?)" % ("|".join(sorted(JOURS, key=len, reverse=True)), _M)
_JUSQU = r"\s*(?:→|->|>|–|—|-|au|jusqu'au|tot en met|t/m|tot|until|till|to|through)\s*(?:(?:%s)\.?\s+)?" % "|".join(sorted(JOURS, key=len, reverse=True))
_PERIODE = re.compile(r"(?<![\d.,/'])" + _DEB + _JUSQU + _FIN)
_PERIODEN = re.compile(r"(?<![\d.,/])(\d{1,2})[./](\d{1,2})[./](20\d\d|\d\d)\s*(?:→|->|>|–|—|-|au|tot|t/m|until|to)\s*(\d{1,2})[./](\d{1,2})[./](20\d\d|\d\d)(?![\d./])")


def periode_dite(texte, auj):
    """La période qu'une page annonce elle-même, année comprise : « 17 avr. → 29 août'27 », « Maintenant → 31 janv.'27 », « 28.11.2026 — 23.05.2027 », même coupée en plusieurs lignes.
    Rend (début ou rien, fin). Une liste de jours d'ouverture ne va pas toujours jusqu'au bout ; ces deux dates-là, si."""
    t = re.sub(r"\s+", " ", sans_accent(texte)); A = lambda s: (lambda n: n + 2000 if n < 100 else n)(int(re.sub(r"\D", "", s))); out = []
    for m in _PERIODE.finditer(t):
        try:
            b = dt.date(A(m.group(7)), MOIS[m.group(6)], int(m.group(5)))
            if m.group(1): out.append((m.start(), None, b)); continue
            mo = MOIS[m.group(3)] if m.group(3) else b.month; y = A(m.group(4)) if m.group(4) else b.year; a = dt.date(y, mo, int(m.group(2)))
            if a > b and not m.group(4): a = dt.date(y - 1, mo, int(m.group(2)))
        except ValueError: continue
        if a < b: out.append((m.start(), a, b))
    for m in _PERIODEN.finditer(t):
        try: a, b = dt.date(A(m.group(3)), int(m.group(2)), int(m.group(1))), dt.date(A(m.group(6)), int(m.group(5)), int(m.group(4)))
        except ValueError: continue
        if a < b: out.append((m.start(), a, b))
    return next(((a, b) for _, a, b in sorted(out, key=lambda x: x[0]) if b >= auj), None)


def archive(texte, auj, tete=None, delai=60):
    """Une page qui ne date que du passé est une archive : « Du 20 octobre au 29 décembre 2024 » n'annonce rien pour l'an prochain, et « 21/02 : Blue Bird » non plus.
    `tete` : les lignes autour du titre, où cette date doit se trouver ; une critique de presse de 2024 citée plus bas ne fait pas une archive.
    Une date sans année mais avec son jour (« dimanche 27 décembre », « jeu 21.01 ») qui tombe juste dans les mois qui viennent prouve le contraire."""
    seuil = auj - dt.timedelta(days=delai); D = datees(texte)
    if not D or max(D) >= seuil or not datees(texte if tete is None else tete): return False
    t = sans_accent(texte); JR = "|".join(sorted(JOURS, key=len, reverse=True))
    paires = [(m.group(1), int(m.group(2)), MOIS[m.group(3)]) for m in re.finditer(r"\b(%s)\.?\s+(\d{1,2})\.?\s+(%s)\b(?!\.?\s*(?:20|['’])\d\d)" % (JR, _M), t)]
    paires += [(m.group(1), int(m.group(2)), int(m.group(3))) for m in re.finditer(r"\b(%s)\.?\s+(\d{1,2})[./](\d{1,2})\b(?![./]\d)" % JR, t)]
    for jr, j, mo in paires:
        for a in (auj.year, auj.year + 1):
            try: d = dt.date(a, mo, j)
            except ValueError: continue
            if auj - dt.timedelta(days=7) <= d <= auj + dt.timedelta(days=330) and d.weekday() == JOURS[jr]: return False
    return True


def zones_scolaires(t):
    """Les passages réservés aux écoles : un spectacle à 10 h un mardi n'est pas ouvert au public."""
    z, p, dans = [], 0, None
    for l in t.split("\n"):
        if len(l) < 40:
            if SCOL.match(l) and not PUBL.match(l): dans = p if dans is None else dans
            elif PUBL.match(l) and dans is not None: z.append((dans, p)); dans = None
        p += len(l) + 1
    if dans is not None: z.append((dans, min(p, dans + 500)))
    for m in re.finditer(r"(?i)\b(?:repr[ée]sentations?|s[ée]ances?|matin[ée]es?|voorstellingen)\s+(?:scolaires?|en scolaire|pour (?:les )?[ée]coles)\b[^\n.;]{0,160}", t): z.append(m.span())      # « Séances scolaires le lun 8 février à 10h et 13h30 », dans une phrase
    return z


JOURS_R = dict(JOURS, mar=1, din=1, maa=0); _J, _JS = "|".join(sorted(JOURS_R, key=len, reverse=True)), _J; _JR = _J      # dans « 20:15 mar. > sam. », mar est un mardi
REGLE = re.compile(r"(?P<h>[01]?\d|2[0-3])\s?[h:u]\s?(?P<m>[0-5]\d)?\s*(?:du\s+)?(?P<a>" + _J + r")\.?\s*(?:>|→|-|–|au|to|tot)\s*(?P<b>" + _J + r")(?![a-z])")
REGLE2 = re.compile(r"(?:du\s+|van\s+|from\s+)?(?P<a>" + _J + r")\.?\s*(?:>|→|-|–|au|to|tot)\s*(?P<b>" + _J + r")\.?\s*(?:a|at|om|:|,)?\s*(?P<h>[01]?\d|2[0-3])\s?[h:u]\s?(?P<m>[0-5]\d)?(?!\d)")
_J = _JS
REL = re.compile(r"rel[aâ]ches?")


REGLE3 = re.compile(r"(?<![\d.:])(?P<h>[01]?\d|2[0-3])\s?[h:u]\s?(?P<m>[0-5]\d)?\s*(?:le\s+|les\s+)?(?P<a>" + _JR + r")s?\.?(?=\s*(?:\n|$|[,;]|rel))")      # « 15:00 dim. »


def regles(t, plages, D, large=False):
    """« 05.11 > 06.12 … 20:15 mar. > sam. … 15:00 dim. … Relâche : les lundis, mar. 15.12 » : les soirées une à une.
    large : une salle de spectacle dont la page n'annonce qu'une période ; la règle peut être écrite loin en dessous."""
    out = []; seule = large and len({(q[0], q[1]) for q in plages}) == 1
    for k, (d0, d1, _, a) in enumerate(plages):
        if (d1 - d0).days > 120 or seule and k: continue
        fin = next((q[3] for q in plages[k + 1:] if q[3] > a), len(t)); z = t[a:a + 6000] if seule else t[a:min(fin, a + 700)]
        M = list(REGLE.finditer(z)) or list(REGLE2.finditer(z))
        if not M: continue
        z = z[max(0, M[0].start() - 40):M[0].start() + 700] if seule else z; dec = a + (max(0, M[0].start() - 40) if seule else 0)
        R_ = []
        for m in M[:3] if seule else M[:1]:
            j0, j1 = JOURS_R[m.group("a")], JOURS_R[m.group("b")]; R_.append(({(j0 + i) % 7 for i in range((j1 - j0) % 7 + 1)}, int(m.group("h")) * 60 + int(m.group("m") or 0)))
        for m in REGLE3.finditer(z): R_.append(({JOURS_R[m.group("a")]}, int(m.group("h")) * 60 + int(m.group("m") or 0)))
        hors, sans = set(), set(); r = REL.search(z)
        if r:
            zr = z[r.end():r.end() + 160]
            for q in re.finditer(r"les?\s+(" + _J + r")s?(?![a-z])", zr):
                if not re.match(r"\s*\d", zr[q.end():]): hors.add(JOURS[q.group(1)])
            sans = {x[2] for x in D if dec + r.end() <= x[0] < dec + r.end() + 160 and x[3] is None}
        d = d0
        while d <= d1:
            if d.weekday() not in hors and d not in sans and not ((d.month, d.day) in ((12, 24), (12, 31)) and any(x[2] == d and x[3] is None for x in D)):      # le soir de Noël, la matinée annoncée remplace la soirée
                for jours, mn in R_:
                    if mn >= 480 and d.weekday() in jours: out.append((d, mn, None, a, 0))
            d += dt.timedelta(days=1)
    return out


DE_A = re.compile(r"\s*(?:,|a|at|om|\||•|·|-)?\s*(?P<h>[01]?\d|2[0-3])\s?[h:.u]\s?(?P<m>[0-5]\d)?\s*(?:-|–|—|>|→|au|to|tot|until|jusqu'au)\s*(?:le\s+)?$")
SCOLC = re.compile(r"(?<![a-z])(?:\d+ classes?|classes? de|(?:de la|et|en) \d(?:re|e|eme)?[^\n]{0,24}(?:primaire|maternelle|secondaire)|special(?:e)? ecoles?|(?:pour|aux) (?:les )?ecoles|uniquement (?:pour )?(?:les )?ecoles)(?![a-z])")


def seances(texte, auj, nuit=False, large=False):
    """Séances [(date, minutes ou None, minutes de fin ou None, position, 1 si seule l'heure des portes est donnée)]
    et plages [(d0, d1, minutes ou None, position)]."""
    t = sans_fermetures(sans_accent(texte)); D = dates(texte, auj); S_, P = [], []
    scol = zones_scolaires(t)
    plaus = lambda h: (h[1] >= 480 or (nuit and h[1] < 300)) and h[1] % 5 == 0
    saute = set()
    for i, (a, b, d, f) in enumerate(D):
        if i in saute: continue
        if i + 1 < len(D) and not (f and f != d) and D[i + 1][0] >= b and not (D[i + 1][3] and D[i + 1][3] != D[i + 1][2]) and D[i + 1][2] > d:
            m = DE_A.match(t, b, D[i + 1][0])         # « du vendredi 29 janvier à 19h au samedi 30 janvier à 10h »
            if m:
                n_, c_ = D[i + 1], int(m.group("h")) * 60 + int(m.group("m") or 0); h2 = heures(t[n_[1]:n_[1] + 40]); saute.add(i + 1)
                if (n_[2] - d).days == 1 and h2 and h2[0][1] <= 720: S_.append((d, c_, h2[0][1], a, 0))
                else: P.append((d, n_[2], c_, a))
                continue
        if not (f and f != d):                       # les dates enchaînées partagent l'heure écrite après la dernière
            for x in D[i + 1:]:
                if x[0] < b: continue
                if x[3] and x[3] != x[2] or not CHAINE.fullmatch(t, b, x[0]): break
                b = x[1]
        suiv = next((x[0] for x in D[i + 1:] if x[0] >= b), len(t))
        z = t[b:min(suiv, b + 170)]
        hs = [h for h in heures(z) if h[3] or plaus(h)]; mn = fin = None; po = 0
        bons = [h for h in hs if not h[2] and not h[3]]
        if bons and bons[0][0] < 130:
            mn = bons[0][1]
            k = hs.index(bons[0])
            if k + 1 < len(hs) and hs[k + 1][3]: fin = hs[k + 1][1]
        elif hs and hs[0][0] < 60 and not hs[0][3]:  # seule l'ouverture des portes est donnée
            mn = hs[0][1]; po = 1
        else:                                      # « 20:30 — 26 décembre » : l'heure précède la date, sur la même ligne
            l0 = t.rfind("\n", 0, a) + 1
            av = [h for h in heures(t[max(l0, a - 24):a]) if not h[2] and plaus(h)]
            if av: mn = av[-1][1]
        if f and f != d: P.append((d, f, mn, a)); continue
        if any(x <= a < y for x, y in scol): continue
        ligne = z[:70].split("\n\n")[0]
        if mn is not None and SCOLP.search(ligne): continue
        if mn is not None and d.weekday() < 5 and mn < 870:      # en semaine, avant 14 h 30
            if SCOLC.search(z[:120]): continue
            if bons and re.match(r"[^\n]{0,7}\*", z[bons[0][0]:]) and "scol" in t:            # « 10h00*+20h00 » : l'étoile, c'est la séance scolaire
                k_ = next((h for h in bons[1:] if not re.match(r"[^\n]{0,7}\*", z[h[0]:])), None)
                if not k_ or k_[0] - bons[0][0] > 16: continue
                bons = [k_]; mn = k_[1]
        S_.append((d, mn, fin, a, po))
        # plusieurs heures le même jour : « 10:00 | 14:00 »
        if mn is not None and len(bons) > 1:
            for h in bons[1:3]:
                entre = z[bons[0][0]:h[0]]
                if len(entre) < 16 and h[1] > mn + 60 and not re.search(r"[a-z]{4}", entre): S_.append((d, h[1], None, a, po))
    S_ += regles(t, P, D, large)
    return S_, P


SEULE = re.compile(r"(?:^|\n)\W*(?:horaires?|heures?|time|uur|uren|aanvang|debut|start|when|quand|a partir de|show|concert)\s*:?\s*\n?\s*(?:a |de |from |van )?([01]?\d|2[0-3])\s?[h:u]\s?([0-5]\d)?(?!\d)")


def heure_seule(texte):
    """« 06.01.2027 … HORAIRE 14:00 à 14:30 » : une heure annoncée à part, quand la page n'en donne pas à côté de la date."""
    t = sans_accent(texte)[:3500]; m = SEULE.search(t)
    if m:
        v = int(m.group(1)) * 60 + int(m.group(2) or 0)
        if v >= 480: return v
    v = {h[1] for h in heures(t[:1500]) if not h[2] and not h[3] and h[1] >= 480 and h[1] % 5 == 0}
    return v.pop() if len(v) == 1 else None


if __name__ == "__main__":
    auj = dt.date(2026, 12, 23)
    E = [("13.05 > 12.06.2027", "2027-05-13>2027-06-12"), ("Thu. 03.12 · 20:30\ntickets: 12€ · doors 19:30", "2026-12-03 20:30"),
         ("12 – 30.10.2021", "2021-10-12>2021-10-30"), ("du 20 au 24 octobre 2026", "2026-10-20>2026-10-24"), ("9 → 20 févr.", "2027-02-09>2027-02-20"),
         ("9 — 27 mars 2027", "2027-03-09>2027-03-27"), ("20 > 29 January 2027", "2027-01-20>2027-01-29"), ("19—20.01.2027", "2027-01-19>2027-01-20"),
         ("Sunday\n13\nDec\n2026\n—\nSunday\n07\nMar\n2027", "2026-12-13>2027-03-07"), ("24 Fév\n-\n28 Fév", "2027-02-24>2027-02-28"), ("Jan 23 – 24, 2027", "2027-01-23>2027-01-24"),
         ("Samedi 26 Décembre 2026 20:30", "2026-12-26 20:30"), ("ME\n13\nJANVIER\n-\n19:00", "2027-01-13 19:00"), ("01.04.2028 • 20:00\n• Ouverture des portes : 19:00", "2028-04-01 20:00"),
         ("Thursday\n21\nJanuary\n2027\nRotonde\n13:00", "2027-01-21 13:00"), ("16 january 2027\n23:00 — 08:00", "2027-01-16 23:00-08:00"),
         ("21 janvier 2027\nOuverture de portes : 19h45\nShow : 20h30", "2027-01-21 20:30"), ("MA\n26\nME\n27 JAN\n01:10\nJANVIER\nMA\n26\n20:30\nME\n27\n10:00\nME\n27\n19:30\nCCU", "2027-01-27|2027-01-26 20:30|2027-01-27 10:00|2027-01-27 19:30"),
         ("24.12.2026 – 11.12.2021", ""), ("jusqu'au 31 janvier 2027", "2026-12-23>2027-01-31"), ("Doors\n18:30\nWhen\nTue. 19 Jan, 2027\nWhere\nRotonde\nDoors\n18:30", "2027-01-19 18:30p"),
         ("3—6 février\nScolaires\n3/02:\n10h\n4/02:\n10h, 13h30\nTout public\n3/02:\n15h\n6/02:\n15h", "2027-02-03>2027-02-06|2027-02-03 15:00|2027-02-06 15:00"),
         ("lun 11.01.2027 10:00 (scolaire)\nmar 12.01.2027 20:00", "2027-01-12 20:00"),
         ("SATURDAY 30.01.2027: 19:30\nORIENTAL", "2027-01-30 19:30"),
         ("Date\nsam.-06.02.2027\n19:30\n(ouverture des portes:\n18:30\n)", "2027-02-06 19:30"),
         ("12.12 > 31.12.2026\n20:15 mar. > sam.\n15:00 mar. 22.12\n15:00 jeu. 24.12\nRelâche :\n• les lundis\n• mar. 15.12\n• ven. 25.12", "*"),
         ("11.01.27 - 20:30", "2027-01-11 20:30"), ("sam 5.09\nà partir de 10h00", ""), ("Fri 22/1\nSun 24/1", "2027-01-22|2027-01-24"),
         ("26.12.26", "2026-12-26"), ("dimanche 27 décembre 2026 à 15h", "2026-12-27 15:00"), ("Prix : 12.50 € ou 10.00", ""), ("Durée 1.10 h", ""),
         ("le 12 et 14 mars 2027", "2027-03-12|2027-03-14"), ("December 31, 2026 | 9pm", "2026-12-31 21:00"), ("vr 15 januari 2027, 20u30", "2027-01-15 20:30"),
         ("1er janvier 2027", "2027-01-01"), ("en 2026-2027", ""), ("mar. 12 janvier 2027 — 20h15", "2027-01-12 20:15"), ("T +32(0) 2 374 64 84", ""), ("2026-12-26T20:30:00", "2026-12-26 20:30"),
         ("Fermé le 25 décembre et le 1er janvier. Fermeture à 16h les 24 et 31 décembre.", ""), ("Le dimanche 3 janvier, l'entrée est gratuite. Fermé le lundi 4 janvier.", "2027-01-03"),
         ("24 & 31 décembre : le musée passe à l'heure des fêtes ! Ouvert de 12h à 16h (dernière entrée à 15h30)\n15-03-2027\n19:00", "2027-03-15 19:00"),
         ("du 3 au 20 mars 2027, sauf le 12 mars", "2027-03-03>2027-03-20"), ("25/12/2026 : gesloten\nvr 15 januari 2027, 20u30", "2027-01-15 20:30"), ("Closed on 25 December and 1 January", ""),
         ("Du 12 mars au 3 avril 2027, fermé le lundi", "2027-03-12>2027-04-03"), ("Fermé le lundi\nsamedi 16 janvier 2027 à 20h", "2027-01-16 20:00"), ("Le 1er mai 2027 : fermé.", ""),
         ("Mardi 19 janvier 2027\n20h\n20 € / 15€", "2027-01-19 20:00"),
         ("le 14 janvier 2027 au Cirque Royal\nTickets en vente à partir du vendredi 27 mars à 10h\n14.01.2027 • 20:00", "2027-01-14|2027-01-14 20:00"),
         ("Les billets seront disponibles dès le 12 mars à 11h.\nvr 15 januari 2027, 20u30", "2027-01-15 20:30"), ("collectif né le 8 mars 2019, à Bruxelles", ""), ("Lun 28 + Mar 29 décembre 2026\n14:00", "2026-12-28 14:00|2026-12-29 14:00"), ("09.02.2027\nDIAGONALE\nMESSMER - 13Hz", "2027-02-09"),
         ("les 30, 31 mars et les 1, 2, 7 avril à 20h00\nles 1, 2 et 9 avril à 14h30\nle 8 avril à 10h30", "2027-03-30 20:00|2027-03-31 20:00|2027-04-01 20:00|2027-04-02 20:00|2027-04-07 20:00|2027-04-01 14:30|2027-04-02 14:30|2027-04-09 14:30|2027-04-08 10:30"),
         ("les 21 et 22 janvier à 20h00\nle 23 janvier à 18h00", "2027-01-21 20:00|2027-01-22 20:00|2027-01-23 18:00"),
         ("ma 29 et me 30 décembre de 14:00 à 16:00\nEt les\nje 24 et je 31 décembre de 10:00 à 12:00", "2026-12-29 14:00-16:00|2026-12-30 14:00-16:00|2026-12-24 10:00-12:00|2026-12-31 10:00-12:00"),
         ("Du vendredi 29 janvier 2027 à 19h au samedi 30 janvier 2027 à 10h", "2027-01-29 19:00-10:00"),
         ("Mardi 22 décembre 2026 14:00\n-\nJeudi 31 décembre 2026 16:00", "2026-12-22>2026-12-31 14:00"),
         ("jeu 11.02 à 10h00* (séance scolaire et associative)\nven 12.02 à 10h00*+20h00", "2027-02-12 20:00"),
         ("Vendredi 05 février 2027 à 10:00\n2 classes de la 1e à la 5e primaire", ""), ("15 février 2027 • 10:00\n70'\nSPECIAL ECOLES", ""),
         ("samedi 6 février 2027 à 15:00\nDès la 1re primaire", "2027-02-06 15:00"), ("Tickets : 12 €\nsam. 16 janvier 2027 à 20h", "2027-01-16 20:00"), ("10 février 2027 00:00 > 14 février 2027 00:00", "2027-02-10>2027-02-14"),
         ("Séances scolaires le lun 8 février à 10h et 13h30, et le mer 10 février à 10h", ""),
         ("21.01 > 24.01.2027\n20:15 mar. > sam.\n15:00 dim.\nRelâche les lundis", "2027-01-21>2027-01-24 20:15|2027-01-21 20:15|2027-01-22 20:15|2027-01-23 20:15|2027-01-24 15:00")]
    def ecrit(s, p):
        f = lambda x: "%02d:%02d" % (x // 60, x % 60)
        return "|".join(["%s>%s" % (a, b) + (" " + f(m) if m is not None else "") for a, b, m, _ in p] + [str(d) + (" " + f(m) if m is not None else "") + ("-" + f(e) if e is not None else "") + ("p" if o else "") for d, m, e, _, o in s])
    ko = 0
    for x, att in E:
        r = ecrit(*seances(x, auj)); ok = r == att or att == "*"; ko += not ok
        print("ok  " if ok else "FAUX", repr(x)[:60], "->", r, "" if ok else "(attendu %s)" % att)
    print(ko, "faux")

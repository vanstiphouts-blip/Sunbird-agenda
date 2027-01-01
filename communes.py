# -*- coding: utf-8 -*-
"""Les agendas que les communes publient elles-mêmes, un lecteur par mise en page : la salle, l'adresse, les séances.
Tous rendent la même fiche que `ixelles.lit`. Une fiche sans adresse ou sans date claire est laissée de côté, jamais devinée."""
import datetime as dt
import re

import ixelles
from dates import annee

CATS = [("Expo", r"expos?|exposition|vernissage"), ("Concert", r"concert|musique"), ("Théâtre", r"th[ée][âa]tre|spectacle"), ("Cinéma", r"cin[ée]ma|film|ciné"), ("Famille", r"kids|enfants?|famille|jeune public"), ("Atelier", r"ateliers?|stages?|cours|formation"),
        ("Festival", r"f[êe]te|festival|brocante|braderie|march[ée]|carnaval|cort[èe]ge"), ("Soirée", r"soir[ée]e|nightlife"), ("Visite", r"visites?|balade|promenade"), ("Rencontre", r"conf[ée]rence|d[ée]bat|lecture|rencontre|s[ée]ance d.information")]
REBUT = re.compile(r"(?i)\b(conseil (?:communal|de police|du cpas)|(?:collecte|don) de sang|aide-m[ée]nag\S*|titres-services|yoga|pilates|zumba|fitness|gym(?:nastique)?|boxe|niveau (?:avanc[ée]|moyen|d[ée]butant)|d[ée]butants?|permanences?|enqu[êe]te publique|commission de concertation|collecte (?:proxy|de d[ée]chets)|proxy ?chimik|tables? de conversation|conversatietafel|espace ouvert|bourse aux|recrutement|job ?day|vaccin|fermeture|service population|inscriptions?)\b")


def _rue(l):
    m = re.match(r"^(?:\d+ )?(.*?),? *(\d+)(?: ?[A-Za-z])?(?:[-/]\d+)?$", l.strip()); m2 = re.match(r"^(\d+)[a-zA-Z]?,? +(\D.+)$", l.strip())
    return (m2.group(2).strip(), m2.group(1)) if m2 else (m.group(1).strip(" ,"), m.group(2)) if m else (l.strip(), None)


def _cat(mots, titre):
    for l in list(mots) + [titre]:
        for k, r in CATS:
            if re.search(r"(?i)(?<!\w)(?:%s)(?!\w)" % r, l): return k
    return None


def anderlecht(tx, carte="", auj=None):
    """« jeu 24/12/2026 - 11:00 », la salle au-dessus de « Adresse », puis toutes les autres dates."""
    m = re.search(r"\n([^\n]+)\nAdresse\n([^\n]+)\n(?:Code postal\n(\d{4})\n)?", tx); t = re.search(r"(?:Aller au contenu principal\n)([^\n]+)\n\w{3} \d\d/\d\d/\d{4}", tx)
    if not m or not t: return None
    fin = tx.split("\nRetrouvez tous les événements", 1)[0]; S = sorted({(dt.date(int(a), int(b), int(c)), int(h) * 60 + int(mi), None) for c, b, a, h, mi in re.findall(r"\b\w{3} (\d\d)/(\d\d)/(20\d\d) - (\d\d):(\d\d)", fin)}, key=lambda s: (s[0], s[1]))
    corps = tx[t.end():m.start()].split("\n", 1)[-1]; P = None
    if len(S) >= 10 and len({j.weekday() for j, _, _ in S}) >= 4 and len({h for _, h, _ in S}) <= 2 and S[0][1] <= 13 * 60: P, S = (S[0][0], S[-1][0]), []      # ouvert presque tous les jours dès onze heures : un musée, pas des séances
    rue, num = _rue(m.group(2)); return {"titre": t.group(1).strip(), "cat": _cat([], t.group(1)) or (P and "Expo") or None, "brut": "autres", "salle": m.group(1).strip(), "rue": rue, "num": num, "cp": m.group(3) or "1070", "S": S, "P": P, "oh": "", "prix": None, "texte": corps}


def saintjosse(tx, carte="", auj=None):
    """« me / 06.01.27 », le titre, ses rubriques, l'heure, le texte, la rue au-dessus de « Voir plan »."""
    m = re.search(r"\n((?:(?:lu|ma|me|je|ve|sa|di)\n\d\d\.\d\d(?:\.\d\d)?\n)+)([^\n]+)\n((?:[^\n]+\n){0,6}?)Facebook Share\n(.*?)\n([^\n]+)\n(1\d{3})\n[^\n]+\nVoir plan", tx, re.S)
    if not m: return None
    auj = auj or dt.date.today(); J = []
    for d, mo, a in re.findall(r"(\d\d)\.(\d\d)(?:\.(\d\d))?", m.group(1)):
        try: j = dt.date(2000 + int(a), int(mo), int(d)) if a else annee(None, int(mo), int(d), auj)      # sans année : la plus plausible autour d'aujourd'hui, pas « cette année » (faux autour du nouvel an)
        except ValueError: j = None
        if j: J.append(j)
    h = re.search(r"(?m)^(\d\d):(\d\d)(?: - (\d\d):(\d\d))?$", m.group(4)); mn = int(h.group(1)) * 60 + int(h.group(2)) if h else None; fi = int(h.group(3)) * 60 + int(h.group(4)) if h and h.group(3) else None
    suite = len(J) == 2 and re.search(r"\n-\n", carte); c = [l for l in carte.split("\n") if l.strip()]; i = next((k for k, l in enumerate(c) if re.match(r"^\d\d:\d\d", l)), None)
    rue, num = _rue(m.group(5)); cat = _cat([l for l in m.group(3).split("\n") if l and l != "Communal"], m.group(2)); sa = c[i + 1].split(",")[0].strip() if i is not None and i + 1 < len(c) else m.group(5)
    return {"titre": m.group(2).strip(), "cat": cat, "brut": "autres", "salle": sa, "rue": rue, "num": num, "cp": m.group(6), "S": [] if suite else [(j, mn, fi) for j in J], "P": (J[0], J[1]) if suite else None, "oh": "", "debut": mn, "prix": 0 if re.search(r"(?im)^gratuit$", tx.split("Voir plan")[-1][:400]) else None, "texte": m.group(4)}


LECTEURS = {"ixelles": lambda tx, carte="", auj=None: ixelles.lit(tx), "anderlecht": anderlecht, "saintjosse": saintjosse}

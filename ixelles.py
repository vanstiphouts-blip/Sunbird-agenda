# -*- coding: utf-8 -*-
"""L'agenda de la commune d'Ixelles (culture.ixelles.be), fiche par fiche.

La commune publie tout ce qui se joue chez elle, Flagey compris, avec la salle, l'adresse, chaque séance et, pour une galerie,
les heures de chaque jour. Tout est écrit de la même façon ; le lire comme une page quelconque perdait l'adresse (une pièce de la
Toison d'Or se retrouvait rue Mercelis) et les heures des galeries."""
import datetime as dt
import re

MOIS = {m: i + 1 for i, m in enumerate("janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split())}
JOURS = dict(zip("lundi mardi mercredi jeudi vendredi samedi dimanche".split(), "Mo Tu We Th Fr Sa Su".split())); ORDRE = list(JOURS.values())
SEANCE = re.compile(r"^(?:%s) (\d{1,2}) (%s) (20\d\d)(?: (?:à|de) (\d\d):(\d\d)(?: à (\d\d):(\d\d))?)?$" % ("|".join(JOURS), "|".join(MOIS)))
PLAGE = re.compile(r"^(\d\d)/(\d\d)/(20\d\d) > (\d\d)/(\d\d)/(20\d\d)$")
CATS = [("Concert", r"musique"), ("Cinéma", r"cin[ée]ma"), ("Expo", r"exposition"), ("Atelier", r"cours|stage|atelier"), ("Famille", r"jeune public|famille|enfant"), ("Visite", r"visite|balade|patrimoine|promenade"),
        ("Festival", r"f[êe]te|festival|march[ée]|brocante|folklore"), ("Rencontre", r"conf[ée]rence|litt[ée]rature|rencontre|d[ée]bat")]


def semaine(lignes):
    """« lundi et mardi: fermé », « samedi: de 14:00 à 18:00 » → « We-Fr 12:00-18:00; Sa 14:00-18:00 »."""
    par = {}
    for l in lignes:
        m = re.match(r"^((?:(?:%s)(?:, | et )?)+): ?(.+)$" % "|".join(JOURS), l)
        if not m: continue
        h = "" if re.match(r"ferm", m.group(2)) else ",".join("%s-%s" % x for x in re.findall(r"de (\d\d:\d\d) à (\d\d:\d\d)", m.group(2)))
        for j in re.findall("|".join(JOURS), m.group(1)): par[JOURS[j]] = h
    out, i = [], 0
    while i < 7:
        h = par.get(ORDRE[i], ""); k = i
        while k + 1 < 7 and par.get(ORDRE[k + 1], "") == h: k += 1
        if h: out.append("%s %s" % (ORDRE[i] if k == i else ORDRE[i] + "-" + ORDRE[k], h))
        i = k + 1
    return "; ".join(out)


def lit(tx):
    """La fiche, ou rien si elle n'a pas la forme attendue."""
    m = re.search(r"\nCatégorie :\n([^\n]+)\nProchaine date :\n[^\n]+\nLieu :\n([^\n]+)\n(?:([^\n]+)\n)?(1\d{3})\b", tx); d = re.search(r"\nDate\n(.*?)\n(?:Lieu|https?://|Informations|Prix|Organisé)", tx, re.S)
    if not m or not d: return None
    L = [l.strip() for l in d.group(1).split("\n") if l.strip()]; S, P = [], None
    for l in L:
        s, p = SEANCE.match(l), PLAGE.match(l)
        if s: S.append((dt.date(int(s.group(3)), MOIS[s.group(2)], int(s.group(1))), int(s.group(4)) * 60 + int(s.group(5)) if s.group(4) else None, int(s.group(6)) * 60 + int(s.group(7)) if s.group(6) else None))
        elif p: P = (dt.date(int(p.group(3)), int(p.group(2)), int(p.group(1))), dt.date(int(p.group(6)), int(p.group(5)), int(p.group(4))))
    px = re.search(r"\nPrix\n(.*?)\n(?:Langues|Accessibilité|Organisé|Informations|Autres|Gérer|http)", tx, re.S); prix = None
    if px:
        v = [0 if re.match(r"(?i)gratuit", l) else float(q.group(1).replace(",", ".")) for l in px.group(1).split("\n") if not re.search(r"(?i)article 27|arts du spectacle|pay what", l) for q in [re.match(r"(\d+(?:[.,]\d+)?) ?€", l)] if q or re.match(r"(?i)gratuit", l)]
        if v: prix = min(v); prix = int(prix) if prix == int(prix) else prix
    c = m.group(1).strip().lower(); corps = tx.split("\nITINÉRAIRE\n", 1)[-1].split("\nDate\n", 1)[0]; rue = (m.group(3) or "").strip()
    n = re.match(r"^(?:\d+ )?(.*?),? *(\d+)(?: ?[A-Za-z])?(?:-\d+)?$", rue)
    return {"cat": next((k for k, r in CATS if re.search(r, c)), None), "brut": c, "salle": m.group(2).strip(), "rue": (n.group(1).strip(" ,") if n else rue), "num": n.group(2) if n else None, "cp": m.group(4), "S": S, "P": P, "oh": semaine(L) if P else "", "prix": prix, "texte": corps}

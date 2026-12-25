# -*- coding: utf-8 -*-
"""Le prix qu'on paie vraiment : le plus petit tarif ordinaire. « dès 8 € » pour un concert à quarante, parce que huit euros est le tarif
Paspartoe, trompe tout le monde. Chaque montant est donc lu avec son étiquette, devant lui, derrière lui ou à la ligne voisine."""
import re

NB = r"\d{1,3}(?:[.,]\d{1,2})?"
SUITE = re.compile(r"(?<![\d.,])((?:%s)(?:\s?(?:€|euros?|eur)?\s?\*{0,2}\s?(?:[-–—/›>|,]|à|to|ou|of|or)\s?(?:€\s?)?(?:%s))*)\s?\*{0,2}\s?(?:€|euros?\b|eur\b)|(?:€|\beur(?:o)?s?)\s?((?:%s)(?:\s?€?\s?\*{0,2}\s?(?:[-–—/›>|,]|à|to|ou|of|or)\s?(?:€\s?)?(?:%s))*)(?![\d.,]*\d)" % (NB, NB, NB, NB), re.I)
REDUIT = re.compile(r"(?i)article ?27|\bart\.? ?27|paspartoe|uitpas|\bsocia|kansentarief|r[ée]dui?[ct]|\bred(?:uced|uctions?)\b|korting|[ée]tudiant|\bstudent|senior|[-<≤] ?(?:de )?\d\d ?(?:ans|jaar|j\b|y)|\+ ?(?:de )?[56]\d\b|\b[56]\d ?(?:ans|jaar)? ?(?:et|en) (?:plus|ouder)|\b[56]\d ?\+|[(\s][-<≤]\s?[1-3]\d\b|^[-<≤]\s?[1-3]\d\b|\b1[28] ?[-–à] ?\d\d ?ans|moins de \d\d|onder de \d\d|demandeu|ch[ôo]meu|sans emploi|dem\. ?emploi|werkzoekend|\bcpas\b|\bocmw\b|\bbim\b|\brvv\b|jeunes?\b|jongeren|youth|young|(?<!non[- ])(?<!niet[- ])\bmembres?\b|(?<!non[- ])(?<!niet[- ])(?<!niet-)\b(?:leden|members?)\b|\bamis\b|\bvrienden\b|groupes?\b|\bgroep|\babo|\bpass\b|museumpass|\bwsl\b|\bpmr\b|fid[ée]lit|\bcart(?:e|a)\b|\bcard\b|enseignant|professeur|\bprof\b|last minute|mod[ée]rateur|accompagn|handicap|fr[èe]res et s|\bcrb\b|\bulb\b|professionnels?|vkrs|cercle\b")
ENFANT = re.compile(r"(?i)\benfants?\b|\bkind(?:eren)?\b|\bchild(?:ren)?\b|\bkids?\b")
PLEIN = re.compile(r"(?i)\bplein|\bnormal|\bstandard|standaard|\badulte?s?\b|volwassen|^\W*tickets?\W*$|pr[ée]vente|presale|voorverkoop|en ligne|\bonline\b|tout public|tous publics|non[- ]membres?|niet[- ]leden|recommand|conseill[ée]|sugg[ée]r|aanbevolen|sur place|ter plaatse|\bcaisse\b|\bkassa\b|\bdoors?\b|individual|individuel|tarif unique|basis")
HORS = re.compile(r"(?i)contribu|soutenir|offrez|repas|\bdons?\b|frais|garderie|brunch|\bmenu\b|assiette|boisson|caf[ée]\b|\bverre|pop-?corn|location|caution|sandwich|catalogue|\blivre\b|\bvinyle|suppl[ée]ment|parking|sauna|vestiaire|abonnement|\bkaution|cocktail|\bcadeau")
GRATUIT = re.compile(r"(?i)^\W*(?:entr[ée]e\s*(?::|est)?\s*)?(?:acc[èe]s libre|entr[ée]e libre et(?: gratuite)?|gratuit|libre|free(?: entrance| entry| admission)?|gratis(?: toegang)?|entr[ée]e (?:libre|gratuite)|vrije toegang|toegang gratis)\W*(?:(?:1|une) (?:boisson|consommation) obligatoire|sur r[ée]servation|mais r[ée]servation .*|op reservatie|[!.])?\W*$")


GRATUIT2 = re.compile(r"(?i)^\W*(?:(?:prix|tarif|prijs|price|p\.?a\.?f\.?)\s*:?\s*)?(?:(?:entr[ée]e|acc[èe]s|toegang|activit[ée]|[ée]v[ée]nement|[ée]v[èe]nement|cet [ée]v[ée]nement est|cette activit[ée] est|c['’]est|deze activiteit is|this (?:activity|event) is|concert)\s+)?(?:gratuite?s?|gratis|free(?: admission| entrance| entry)?|libre(?: et gratuite?)?)\b(.*)$")
# ce qui peut suivre sans rien retirer : « sur réservation », « zonder inschrijving » ; mais « gratuit pour les moins de 12 ans » n'est gratuit que pour eux
APRES_GRATUIT = re.compile(r"(?i)^(?:(?:sur|sans|avec|mais|et|il faut|s['’]inscrire|met|zonder|maar|op|with|without|but|only|upon|r[ée]servations?|r[ée]server|inscriptions?|inschrijving(?:en)?|inschrijven|reservaties?|reserveren|reservering|booking|registration|obligatoires?|n[ée]cessaires?|requise?s?|verplicht|aanbevolen|conseill[ée]e?s?|recommand[ée]e?s?|essential|required|recommended|is|est|souhait[ée]e?s?|gewenst|pr[ée]alable|dans la limite des places(?: disponibles)?|repas compris|incl|maaltijd|needed|[àa] l['’]adresse.*|[àa] partir du.*|\S+@\S+)(?!\w)|[\W\d])*$")


def libre(l):
    """« Entrée gratuite, sans réservation », « Gratis, met inschrijving », « Cette activité est gratuite. » : libre pour tous."""
    if GRATUIT.match(l): return True
    k = GRATUIT2.match(l) if len(l) < 140 else None
    return bool(k and APRES_GRATUIT.match(k.group(1)) and not re.search(r"€|\beuros?\b", l))


def _val(s): return [float(x.replace(",", ".")) for x in re.findall(NB, s)]


NU = re.compile(r"^[\d.,\s/|>–—-]*$")
PASSE = re.compile(r"(?i)\b(?:avec|gr[âa]ce au) (?:le|un|ce) pass\b|\bpass\b[^.]{0,60}\b(?:les )?\d+ (?:spectacles|films|s[ée]ances|concerts)|\bles \d+ spectacles\b[^.]{0,40}\btarifs?\b")


def _joint(lignes):
    """« 10 / 13 / 17 / 22 / 27 € », un nombre par ligne : une seule échelle de prix, dont on choisit le barreau. Et ce que coûte un pass de trois spectacles n'est pas le prix d'un spectacle."""
    out, file, passe = [], [], False; S = [l.strip() for l in lignes]; T = []; i = 0
    while i < len(S):                              # « € » seul sur sa ligne, le nombre à la suivante (Bozar, Botanique), ou l'inverse
        if re.fullmatch(r"€|EUR", S[i]):
            if i + 1 < len(S) and re.fullmatch(NB + r"(?:\s?/\s?" + NB + ")*", S[i + 1]):
                T.append("€ " + S[i + 1]); i += 2
                while i + 1 < len(S) and re.fullmatch(r"[-–—/›>]", S[i]) and re.fullmatch(NB, S[i + 1]): T[-1] += " - " + S[i + 1]; i += 2      # quatre rangs de fauteuils : « € / 62 / - / 92 / - / 122 »
                continue
            if T and re.fullmatch(NB, T[-1]): T[-1] += " €"; i += 1; continue
        T.append(S[i]); i += 1
    for l in T:
        if PASSE.search(l) and l.endswith(":"): passe = True; out += file + [l]; file = []; continue
        if passe:
            if re.search(r"€|\beuros?\b", l) or re.search(r"(?i)^tarif", l): continue
            passe = False
        if NU.match(l) and (l == "/" or re.search(r"\d", l)) and len(l) < 40: file.append(l); continue
        if file and re.match(r"^(?:[/|>–—-]\s*)?\d{1,3}(?:[.,]\d\d?)?(?:\s*[/|>–—-]\s*\d{1,3})*\s?€$", l) and (sum(bool(re.search(r"\d", x)) for x in file) > 1 or l[0] in "/|>" or file[-1][-1:] in "/|>"):
            out.append(re.sub(r"(?:\s*/\s*)+", " / ", " / ".join(file + [l])).strip(" /")); file = []; continue
        out += file + [l]; file = []
    return out + file


def montants(lignes):
    """[(valeur, genre)] : « p » plein tarif, « r » réduit, « e » enfant, « n » on ne sait pas."""
    out = []; L = _joint(lignes)
    seul = lambda l: not re.sub(r"[\d.,\s€*+()/›>|–—-]|euros?|eur", "", l, flags=re.I)
    for i, l in enumerate(L):
        if len(l) > 400: continue
        M = list(SUITE.finditer(l))
        if not M: continue
        if len(l) > 60 and len(M) < 3 and not re.match(r"\W*\d", l) and not re.search(r"(?i)\b(prix|tarifs?|entr[ée]es?|billets?|tickets?|prijs|toegang|inkom|price|admission|par personne)\b", l): continue
        rubrique = bool(i and re.match(r"(?i)^\W*(?:prix|tarifs?|tarieven|prijs\??|prices?|pricing|entr[ée]es?|inkom)\W*$", L[i - 1]))      # « Tarif / : 45 € (brunch à volonté + show) » : sous ce titre, tout est un prix
        devant = bool(re.sub(r"[\s(\[:•·>*▶︎♦–—-]", "", l[:M[0].start()])); solo = seul(l)
        for k, m in enumerate(M):
            avant = l[(M[k - 1].end() if k else 0):m.start()]; apres = l[m.end():(M[k + 1].start() if k + 1 < len(M) else len(l))]
            if re.search(r"\+\s*$", avant) and (k or re.search(r"\d|€|mus[ée]e|entr[ée]e", avant)): continue                       # « 140 € + 2 €/pers. », « entrée au musée + 5 € » : un supplément
            if not rubrique and (HORS.search(avant[-60:]) or HORS.search(apres[:40]) and not devant): continue
            if solo:
                p = next((x for x in reversed(L[max(0, i - 6):i]) if x and not seul(x)), "") if all(seul(x) for x in L[max(0, i - 1):i]) else (L[i - 1] if i else ""); s = L[i + 1] if i + 1 < len(L) else ""
                p = "" if len(p) > 60 else re.sub(r"\d{1,2}\s?[:h]\s?\d\d(?:\s*[-–—>]\s*\d{1,2}\s?[:h]\s?\d\d)?", "", p); s = "" if len(s) > 80 or SUITE.search(s) else s
                et = s if s.startswith((":", "(", "-", "–")) else p if (REDUIT.search(p) or PLEIN.search(p) or ENFANT.search(p)) and not SUITE.search(p) else s if (REDUIT.search(s) or PLEIN.search(s) or ENFANT.search(s)) else ""
            else:
                devant_ = devant or bool(k and re.search(r":\s*$", avant)); apres_ = re.sub(r"[(\[,;|/]?[^(\[,;|/]*:\s*$", "", apres) if k + 1 < len(M) and not devant else apres      # « 30 €/atelier (étudiant·es : 20 €) » : l'étiquette du second n'est pas celle du premier
                et = avant if devant_ else apres_
                if devant and re.match(r"\s*(?:\((?! ?(?:gratuit|gratis|free))|/ ?(?:enfant|adulte|kind))", apres): et = (avant if not re.search(r"(?i)^\W*(?:prix|tarifs?|prijs|entr[ée]e|inkom|et|en|and)\W*$", avant) else "") + " " + apres[:46]
                elif not devant_ and not apres.strip(" .)*-–"): et = L[i - 1] if i and len(L[i - 1]) < 50 and not SUITE.search(L[i - 1]) else ""
                et = et[-90:] if devant_ else et[:90]
            if re.search(r"(?i)tout public|tous publics", et) and not re.search(r"(?i)\babo", et): et = "plein"             # « TOUT PUBLIC•SENIOR•PMR €42 »
            v = [x for x in _val(m.group(1) or m.group(2)) if 2 <= x <= 250]
            if not v: continue
            g = "b" if re.search(r"(?i)early ?-?birds?", et) else "e" if re.match(r"(?i)\s*(?:/|par)\s?(?:enfant|kind|child)\b", apres) and not re.search(r"(?i)\+|et |en |and ", apres[:14]) and not REDUIT.search(avant[-60:]) else "p" if re.search(r"(?i)(?:à partir de|d[èe]s|from|vanaf)\W*$", avant) and not REDUIT.search(et) else "p" if PLEIN.search(et) and not REDUIT.search(et) and not ENFANT.search(et) else "r" if REDUIT.search(et) else "e" if ENFANT.search(et) else "n"
            out += [(x, g) for x in v]
    return out


def lit(lignes, famille=False, ordre=None):
    """0 si l'entrée est libre pour tous, sinon le plus petit tarif ordinaire, sinon rien. `ordre` : une maison qui écrit « 26 € / 20* / 14 » donne d'abord (ou en dernier) le plein tarif."""
    L = _joint(lignes)
    M = montants(L)
    if any(l == "Gratuité" and i + 1 < len(L) and re.match(r"(?i)toujours|always|altijd", L[i + 1]) for i, l in enumerate(L)): return 0
    for i, l in enumerate(L):                       # « Gratuit », tout seul ; mais « Gratuit / : moins de 18 ans » n'est gratuit que pour eux
        if libre(l) and not re.search(r":\s*$", l):      # « Gratuit : », suivi de ceux pour qui ça l'est, n'est qu'une étiquette
            s = L[i + 1] if i + 1 < len(L) else ""; p = L[i - 1] if i else ""
            if (s.startswith((":", "(")) or REDUIT.search(p) or ENFANT.search(p)) and M: continue
            if any(g in "pn" for _, g in M) and not re.search(r"(?i)^(?:prix|tarifs?|prijs|price|entr[ée]e|inkom)\W*$", p): continue
            return 0
    for i, l in enumerate(L):                       # « Prix libre : / 0, 5, 10 ou 15 € », « PWYC à partir de 0 € »
        if re.search(r"(?i)prix libre|participation libre|pay what you|\bpwyc\b|vrije bijdrage", (L[i - 1] if i else "") + " " + l) and re.search(r"(?:^|[^\d.,])0(?:[.,]00?)?\s?(?:€|,|/|-|–)", l) and "€" in l: return 0
    if not M: return None
    echelle = next((x for x in ([y for y, _ in montants([l])] for l in L if re.match(r"\W*1[.,]25\s?€\s?/", l)) if len(x) >= 4), None) if ordre == "avant-dernier" else None
    if echelle: v = [echelle[-2]]                  # Le 140 : « 1,25€ / 6€ / 10€ / 15€ / 20€ / 25€ », le dernier est un tarif de soutien
    elif ordre and ordre != "avant-dernier": v = [M[0 if ordre == "premier" else min(len(M), 2) - 1][0]]
    else:
        v = [x for x, g in M if g == "p" or famille and g == "e"] or [x for x, g in M if g == "n"] or [x for x, g in M if g == "e"] or [x for x, g in M if g == "b"]
    if not v: return None
    m = min(v); return None if m > 120 else int(m) if m == int(m) else round(m, 2)


if __name__ == "__main__":
    T = [("Prijs / Gratis, zonder inschrijving", 0), ("Prijs / Gratis, met inschrijving", 0), ("Entrée gratuite, sans réservation", 0), ("Entrée gratuite, réservation obligatoire", 0), ("Prix / Cette activité est gratuite.", 0), ("Gratuit - inscription", 0), ("Free admission, booking essential", 0), ("★ C’est gratuit mais il faut s’inscrire > 02/343.87.38 –", 0),
         ("Prijs / : gratis tot 23 jaar, 15 euro (voor de 6 sessies) vanaf 24 jaar", None), ("Gratuit pour les moins de 12 ans", None), ("Gratuité / Acheter", None), ("Gratuit (entrée au musée non comprise)", None), ("Cette activité est gratuite, vous payez simplement votre billet d’entrée pour le musée.", None), ("P.A.F : gratuit", 0), ("Accès gratuit aux expositions pour les moins de 18 ans", None), ("Gratuit et", 0), ("Entrée libre / Tarif / 12 €", 12),
         ("Tarif / : 30 euros/atelier (étudiant·es : 20 euros)", 30), ("Prix libre : / 0, 5, 10 ou 15 €", 0), ("Tarif / : PWYC à partir de 0 €", 0), ("Tarif / : 19€ (prix plein) | 12€ (tarif réduit : étudiant·es de moins de 25 ans, artistes)", 19), ("Tarif / : 25€* par séance - 15€* pour les moins de 15 ans et 280€* pour le cycle de 14 ateliers", 25), ("19:00 - 20:00 / € / 5.00 / S’inspirer du Vivant", 5), ("Tarifs / MyBozar Card / € / 47 / - / 69 / - / 114 / < 26 MyBozar Card / € / 31 / - / 46 / Standard / € / 62 / - / 92 / - / 152 / Places d'écoutes / € / 30 / Carte : Intervention Majorée / € / 31", 62), ("Tarif réduit : 10€ par enfant / Tarif conseillé : 30€ / Tarif solidaire 40€", 30), ("Tarifs / MyBozar Card / € / 6 / < 26 MyBozar Card / € / 4 / Standard / € / 8 / < 26 ans / € / 6", 8), ("Bota'Carte / € / 9 / Ticket / € / 12 / Combi Ticket / € / 20", 12), ("Entrée gratuite — 1 boisson obligatoire / Tarif membres / € 0 / Tarif non-membres / € 0", 0), ("Tarif / 12 / €", 12), ("0 €* / Gratuit : / voir pages infos pratiques", None), ("8 € / 0 €* / Gratuit : / voir pages infos pratiques", 8), ("Tickets / Étudiant / € 32 / Paspartoe/UiTPAS (tarif social) / € 8 / Article 27 / € 1.25 / Tickets / € 40 / À la caisse / € 41 / Frais de résa compris", 40), ("Prix: 140€ + 2€/pers (visite de 2 salles au musée BELvue)", None), ("Chaque visiteur, par l’achat de son billet, contribue à hauteur de 2 € pour soutenir la restauration continue de ce lieu", None),
         ("Tarifs / 18 € / : tarif standard / 14 € / : 65 ans et plus / 9 € / : 18-25 ans, demandeurs d'emploi / Gratuit / : moins de 18 ans, museumPASSmusées", 18), ("Prix / 20 € - Normal / 15 € - Enfants / 1.25 € - Article 27", 20), ("Tarif membres / € 21 / Tarif non-membres / € 23", 23), ("TARIFS / 18€ : tarif plein / 13€ : MuseumPass*, Amis des Musées, chômeurs, seniors, étudiants -26 ans", 18),
         ("> Prix plein adulte : 12 euros / > Prix plein enfant : 8 euros / > Art. 27 : 1,25 euros", 12), ("€15 / Presale / €20 / Doors / Buy tickets", 15), ("Tarif plein enfant (moins de 18 ans) : 8 € / Tarif plein adulte : 12 € / Tarif de groupe (10 personnes et plus) : 5€", 12), ("TOUT PUBLIC €35 SENIOR•PMR €34 WSL €33 ÉTUDIANT•DEM. EMPLOI €25 ABO TOUT PUBLIC €32 ABO SENIOR•PMR €31", 35),
         ("Entrée : 15 euros en prévente et 20e sur place", 15), ("Prix d’entrée : 20€ (Tarif unique)", 20), ("10€ - 15€ - 20€", 10), ("Prix / Standard : 15 € / Seniors : 10 € / Etudiants : 5 € / Cercle de la Villa : Gratuit", 15), ("Tarifs / -18 : 10 € / Young Opera : 10 › 20 € / -30 : 10 › 25 € / Standard : 12 › 50 €", 12), ("Tarifs / 12€ / -30 et +65 : 8€ / -18 : 6€", 12),
         ("Tarifs : / Plein : 12 € / Jeunes (-26 ans) : 6 € / Enfants (-13 ans) : gratuit", 12), ("5€/enfant et 15€/adulte)", 15), ("15€ plein tarif / 10€ demandeurs d’emploi, étudiant.es, membres de la JS / 9€ étudiant.es CRB/KCB, carte ULB Culture / 8€ membres Les Lundis d’Hortense", 15), ("€16 / €8 students / €12 reduced/social", 16), ("Théâtre, Vaudeville • fr • 2h45 • 15+ • 10€ > 35€", 10), ("Prix / Adultes : 25€ / Enfants: 20€", 25),
         ("Tarifs : Adulte 28€ – Étudiant 11€ – Senior 24€", 28), ("Tarifs / Pay what you can / 10 / 13 / 17 / 22 / 27 €", 10), ("Avec le Pass Radio Live, vous pouvez réserver les 3 spectacles à des tarifs avantageux : / Tarif plein : 50€ / Tarif soutien : 70€ / Tarif réduit : 30€ / Merci", None), ("11 € / 14 € / 16 € / 18 € / 20 € / 22 €", 11), ("6-12-18€ *", 6), ("tarif : 08 /12€ · à partir de 10ans", 8), ("prix d’entrée à partir de 5€ / (prix conseillé 13€) / article 27 / 1,25€", 5), ("Individual visitor / € 12 / Reductions / € 8, € 5, € 125 & € 0", 12), ("Prijs: 20 euro voor 4 sessies. / Paspartoe tegen kansentarief: 4 euro voor 4 sessies.", 20),
         ("Prix / Gratuit", 0), ("Entrée libre", 0), ("À partir de 18 ans / Entrée au musée + 5,00 €.", None), ("BUY TICKETS: 10€ / Tickets", 10), ("TOUT PUBLIC•SENIOR•PMR•WSL €42 ÉTUDIANT•DEM. EMPLOI €31 ABO UNIQUE €39", 42), ("Dates & Tickets / early birds 19€", 19), ("beurscafé / €5 / 19:30 (open)", 5), ("Tarifs / : 45€ (brunch à volonté + show)", 45), ("Tarif / : 19€ (plein) | 12€ (réduit : étudiant·es, moins de 25 ans, artiste, prof, chômeur·euse, senior) | Art. 27", 19), ("Tarif / : Entrée libre et / gratuite", 0), ("Gratuité / Toujours", 0), ("Gratuité / Accès libre.", 0), ("Gratuité / 0 - 12 ans Gratuit / + 12 ans 8€ / Tarif réduit 5€", 8), ("Billets à partir de 48 €", 48), ("8€ : enfants / 13€ : MuseumPass*, Amis des MRBAB / 18€ : adultes / (visite + ticket d'entrée)", 18), ("Prix : 28 € - Normal", 28), ("€41 > €5", 5), ("Tarifs / : 15€ early birds | 17€ prévente | 20€ sur place", 17), ("Dates & Tickets / Gratuit", 0), ("12 € PRESALES | 15€ DOORSALES", 12),
         ("Tarifs : Adultes : 5€ | Étudiants, chômeurs, professeurs, moins valides, +65 ans : 3€ | Groupes : 3€ | -12 ans : Gratuit", 5), ("Offrez un repas de nouvel an à une personne sans abri pour 5 € ❤️", None), ("à partir de 9 € (prix suggéré 12 €) / ▶︎ Sur place : 15 € / ▶︎ Article 27: 1,25 €", 9), ("Prix : 6,00 € (gratuit pour les enseignants accompagnateurs)", 6)]
    faux = 0
    for t, a in T:
        r = lit(t.split(" / ")); faux += r != a
        if r != a: print("FAUX", t[:90], "→", r, "au lieu de", a, montants(t.split(" / ")))
    faux += lit(["Tarifs", "1,25€ / 6€ / 10€ / 15€ / 20€ / 25€", "PASS 4 et 6"], False, "avant-dernier") != 20
    print(len(T), "tarifs,", faux, "faux")

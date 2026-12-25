# -*- coding: utf-8 -*-
"""Où joue-t-on vraiment ?

Les salles s'invitent entre elles : le Kaaitheater joue au Théâtre National, le Varia aux Tanneurs, une tournée passe par Huy.
La fiche de l'organisateur le dit toujours, mais jamais au même endroit : à côté de chaque date, au-dessus de la première,
sous « Lieu », ou dans une phrase (« Présenté au KVS »). On ne retient qu'une ligne qui n'est rien d'autre qu'un nom de salle :
« Orchestre symphonique de la Monnaie » ou « Coproduction : Théâtre National » n'en sont pas.
"""
import re
import unicodedata

SALLES = []          # (nom, motif, lat, lon) ; lat None : hors de la Région


def plat(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower().replace("œ", "oe").replace("’", "'")) if not unicodedata.combining(c))


COMMUNES = "anderlecht auderghem oudergem berchem sainte agathe sint agatha evere forest vorst ganshoren ixelles elsene jette koekelberg molenbeek saint jean jans gilles gillis josse joost ten noode node schaerbeek schaarbeek uccle ukkel watermael watermaal boitsfort bosvoorde woluwe lambert lambrechts pierre pieters haren laeken laken neder over heembeek"
NEUTRES = set(("theatre theater schouwburg cinema salle zaal grande grand petite petit kleine grote studio studios bol box top bar foyer hall halle halles rotonde orangerie club flex centre center centrum culturel cultureel "
               "bruxelles brussel brussels wallonie bruxelle be belgique belgie b a au aux la le les l de du des d en et and the at in op te van het een chez sur dans to pour hors murs buiten huis presente presentee presentes lieu ou where waar location locatie adresse salles "
               "henry boeuf terarken m rue avenue av place chaussee boulevard bd quai square straat laan plein tel ").split() + COMMUNES.split())
AVANT = NEUTRES | set("lundi mardi mercredi jeudi vendredi samedi dimanche janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre jan janv fev fevr avr juil sept oct nov dec representation representations spectacle spectacles joue jouee se tient jouent ont a lieu rendez vous rdv dates date".split())
RUE = re.compile(r"\b(rue|avenue|av|place|chaussee|boulevard|bd|quai|square|galerie|\w*straat|\w*laan|\w*plein|parc|esplanade|cours|salle|studio|zaal|entree)\b")
CREDIT = re.compile(r"(?i)^\W*(?:une? |en |avec )?(?:co[- ]?)?(?:productions?|r[ée]alisations?|producti\w+|pr[ée]sentations?|coproducti\w+|co-?pr[ée]sent\w+|partenaires?|partners?|soutien|aide|avec le soutien|avec l'aide|merci|remerciements?|diffusion|accueil en r[ée]sidence|r[ée]sidences?|cr[ée]ation|billets?|tickets? via)\b[^\n]{0,40}$")
TOURNEE = re.compile(r"(?i)^\W*(?:en tourn[ée]e|tourn[ée]es?|tour ?dates?|dates de tourn[ée]e|on tour|speellijst|[ée]galement (?:à|au|en)|ailleurs|autres dates)\b[^\n]{0,30}$")
ETIQ = re.compile(r"(?i)^(?:\W*(?:lieux?|o[uù]\s*\??|where|waar|locatie|location|adresse|venue|place|plaats|📍)\s*:?\s*|\s*📍\s*(?:au|aux|à la|à l['’]|à|chez)?\s*)$")
FIN = re.compile(r"(?i)^\W*(?:save the date|(?:à )?(?:voir|lire|d[ée]couvrir) aussi|vous (?:aimerez|pourriez)|dans le m[êe]me|autres (?:spectacles?|[ée]v[ée]nements?|dates|repr[ée]sentations)|prochainement|[ée]galement (?:à l'affiche|au programme)|ook interessant|you may also|related|suivez (?:nous|toutes)|[ée]v[ée]nements li[ée]s)")
ERRANT = re.compile(r"(?i)^\W*(?:rendez-vous|soir[ée]es?|spectacles?|festival) (?:itin[ée]rant|nomade)")
MURS = re.compile(r"(?i)hors[- ](?:les[- ])?murs|buiten de muren|op verplaatsing|off[- ]?site")
BOUTON = re.compile(r"(?i)^\W*(?:tickets?|billets?|billetterie|acheter|r[ée]server|r[ée]servations?|complet|sold ?out|volzet|uitverkocht|liste d.attente|wachtlijst|waiting|info|plus d|en savoir|buy|book|koop|gratuit|free|gratis|annul|derni[eè]res?|laatste|last|quelques places|prochainement|bient[oô]t|soon|ouverture|portes|doors|deuren|\d|€|\+|-|–|bord de sc|rencontre|audiodesc|surtitr|matin[ée]e|soir[ée]e|premi[eè]re|avant-premi|lsfb|relax|[a-z]{2,3}\.?$)")
_VILLES = ("Huy|Li[èe]ge|Luik|Arlon|Bertrix|Tournai|Doornik|Namur|Namen|Mons|Bergen|Charleroi|La Louvi[èe]re|Verviers|Wavre|Waver|Ottignies|Louvain|Leuven|Nivelles|Nijvel|Braine|Waterloo|Genappe|Rixensart|Gembloux|Dinant|Ciney|Marche-en-Famenne|"
           "Bastogne|Libramont|Virton|Spa|Stavelot|Malmedy|Eupen|Vis[ée]|Seraing|Herstal|Waremme|Hannut|Ath|Soignies|Enghien|Lessines|Mouscron|Moeskroen|Comines|Binche|Thuin|Chimay|Couvin|Philippeville|Florennes|Fosses-la-Ville|Sambreville|Andenne|Engis|"
           "Ch[êe]n[ée]e|Colfontaine|Quaregnon|Dour|Bernissart|P[ée]ruwelz|Leuze|Ittre|Tubize|Tubeke|Jodoigne|Perwez|Beauvechain|Amay|Flemalle|Fl[ée]malle|Welkenraedt|Habay|Neufch[âa]teau|Rochefort|Beauraing|Gand|Gent|Ghent|Anvers|Antwerpen|Antwerp|Bruges|Brugge|Malines|Mechelen|"
           "Aalst|Alost|Hasselt|Kortrijk|Courtrai|Oostende|Ostende|Genk|Roeselare|Sint-Niklaas|Turnhout|Vilvoorde|Vilvorde|Dilbeek|Lokeren|Ronse|Renaix|Oudenaarde|Audenarde|Geel|Herentals|Lier|Tienen|Tirlemont|Diest|Aarschot|Overijse|Tervuren|Zaventem|Grimbergen|Strombeek|Meise|Wemmel|Asse|Ternat|"
           "Ninove|Geraardsbergen|Zottegem|Deinze|Eeklo|Knokke|Blankenberge|Ieper|Ypres|Poperinge|Diksmuide|Veurne|Menen|Waregem|Izegem|Tielt|Torhout|Maasmechelen|Tongeren|Sint-Truiden|Bilzen|Beringen|Lommel|Heist|Boom|Mortsel|Berchem \\(Antwerpen\\)|Halle|Hal|Beersel|Sint-Pieters-Leeuw|"
           "Paris|Lille|Rijsel|Amsterdam|Rotterdam|Utrecht|Den Haag|La Haye|Groningen|Maastricht|Eindhoven|Tilburg|Breda|Luxembourg|Esch|Lyon|Marseille|Avignon|Gen[èe]ve|Lausanne|Z[üu]rich|Berlin|Hamburg|K[öo]ln|Cologne|M[üu]nchen|Essen|D[üu]sseldorf|Aachen|London|Londres|Manchester|Rennes|Nantes|Bordeaux|Toulouse|Strasbourg|Reims|Amiens|Dunkerque|Roubaix|Tourcoing|Valenciennes|Maubeuge|Montr[ée]al|Vienne|Wien|Salzburg|Milano|Milan|Roma|Rome|Madrid|Barcelona|Barcelone|Lisbonne|Lisboa|Porto|Stockholm|Copenhague|Oslo|Helsinki|New York|Tokyo|Istanbul|Ath[èe]nes|Athens")
ENDROIT = re.compile(r"(?i)\b(cc|gc|cultuurcentrum|cultuurhuis|centre culturel|centro cultural|maison (?:de (?:la )?)?culture|schouwburg|theater|th[ée][âa]tres?|kunstencentrum|festspielhaus|concertgebouw|philharmoni\w+|sc[èe]nes?|cirque|cin[ée]ma|desingel|singel|minard|casino|op[ée]ra|manège|foyer|salle|zaal|kulturzentrum|arena|ferme|ch[âa]teau|[ée]curies|centre|festival|bijloke|handelsbeurs|vooruit|toneelhuis|ntgent|campo|stuk|c-mine|hall|auditorium|abbaye|[ée]glise|biblioth\w+|gemeenschapscentrum|m[ée]tarage)\b")
SEULE = re.compile(r"^\W*(?:%s)\W*(?:\([A-Z]{1,3}\))?$" % _VILLES, re.I)                 # « Charleroi », « LIÈGE »
AU_BOUT = re.compile(r"(?:[,(@/–—·|-]\s*|\b(?:de|d'|à|van|te|in|CC|GC|cc|culture|culturel|cultuurcentrum|cultuurhuis|schouwburg|theater|th[ée][âa]tre)\s+)(?:%s)\W*(?:\([A-Z]{1,3}\)|,? [A-Z]{2})?\W*$" % _VILLES, re.I)      # « Maison de la Culture, Arlon », « CC BERTRIX »
EN_TETE = re.compile(r"^(?:[A-ZÉÈ][\w'’-]+(?:[ -][A-ZÉÈ][\w'’-]+)*),\s+(?:[A-Z]{2},\s+)?[A-Z]")           # « Kortemark, CC De Beuk », « Istres, FR, Scènes et Cinés »
FAUX = re.compile(r"(?i)\b(orchest\w*|ch[oœ]e?ur|ensemble|mus[ée]e|compagnie|cie|chauss[ée]e|rue|avenue|steenweg|straat|baron\w*|duc|comte|quatuor|quartet|chorale|conservatoire|universit\w+|ligue|club|avec|with|met|par|by)\b|^\d{4}\b")


def hors(l):
    """Une ligne qui nomme une ville ou une salle d'ailleurs."""
    if len(l) > 80 or FAUX.search(l) or re.search(r"[.!?;:]\s", l) or re.match(r"[a-zà-ÿ]", l) and not re.search(r"\s[-–]\s|,|^(?:cc|gc)\b", l): return False
    return bool(SEULE.match(l) or AU_BOUT.search(l) and (ENDROIT.search(l) or l.count(",") == 1 and len(l.split()) <= 6))


def salle_de(l, chez=None):
    """La salle connue dont cette ligne est le nom, et rien d'autre ; False hors de la Région ; None sinon."""
    l = re.sub(r"\s+", " ", l).strip()
    if not 1 < len(l) <= 110: return None
    s = re.sub(r"\s*\([^)]*\)?", " ", l).strip() or l
    for nom, rx, la, lo in SALLES:
        if la is None: continue
        m = rx.search(s)
        if not m: continue
        av, ap = plat(s[:m.start()]), plat(s[m.end():]); mots = re.findall(r"[a-z]{2,}", av); suite = re.findall(r"[a-z]{2,}", ap)
        if any(w not in AVANT for w in mots): continue
        if all(w in NEUTRES for w in suite) or (re.match(r"\s*[-,–—:·|•/]", ap) and (RUE.search(ap) or re.search(r"\b1[0-2]\d0\b", ap)) and len(suite) <= 9): return (nom, la, lo)
    for nom, rx, la, lo in SALLES:                    # « Westrand » : connue, et hors de la Région
        if la is not None or len(s) > 60 or FAUX.search(s): continue
        m = rx.search(s)
        if m and all(w in AVANT for w in re.findall(r"[a-z]{2,}", plat(s[:m.start()] + " " + s[m.end():]))): return False
    return False if hors(l) else None


PHRASE = (r"(?i)^\W*(?:(?:ce |le |un |des )?(?:spectacle|repr[ée]sentations?|s[ée]ances?|concert|soir[ée]e|[ée]v[ée]nement|visites? guid[ée]es?|atelier|rencontre|conf[ée]rence)s?\s*|hors[- ]les[- ]murs\s*|pr[ée]sent[ée]e?s?\s*|accueillie?s?\s*|lieu\s*:?\s*|o[uù]\s*:?\s*|"
          r"\d[\d\s>.,–—-]*(?:janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre)?\s*(?:20\d\d)?\s*)?"
          r"(?:(?:est|sont|a|ont|se)\s+)?(?:pr[ée]sent[ée]e?s?|jou[ée]e?s?|lieu|jouent?|jouera|tient|tiendra|d[ée]roule\w*|hors les murs)?\s*[,:]?\s*(?:→|📍|@|>)?\s*(?:au|à la|à l['’]|aux|à|chez|dans la|→|📍|@|:|,)\s*(?:th[ée][âa]tre\s+|cin[ée]ma\s+)?(?:la |le |les |l['’])?$")


def phrase(l):
    """« Les représentations ont lieu au Théâtre Varia (rue du Sceptre, 78) », « 7 > 11 avril 2027 → Théâtre des Martyrs »."""
    if len(l) > 260 or CREDIT.match(l): return None
    for nom, rx, la, lo in SALLES:
        if la is None: continue
        for m in rx.finditer(l):
            a = l[:m.start()]
            if re.match(PHRASE, a) and not re.search(r"\b(?:19\d\d|20[01]\d|202[0-5])\b", l) and not re.match(r"(?i)\s*(?:de|du|d['’])\s+[A-Z]", l[m.end():]): return (nom, la, lo)
    return None


VILLE_EN_TETE = re.compile(r"^(?:%s)(?:\s*,\s*|\s+[-–|·]\s+)\S" % _VILLES, re.I)          # « Kortrijk, Schouwburg »
NUM_AVANT = re.compile(r"(?i)(?<![\d.])(\d{1,3})\s?[a-z]?,?\s+((?:rue|avenue|place|chauss[ée]e|boulevard|quai|square|dr[èe]ve|all[ée]e|impasse|parvis)\s[^\n,;()|0-9]{3,40})(?=,?\s*(?:1[0-2]\d0\b|$))")


def inconnue(l):
    """Une ligne qui a tout d'une salle qu'on ne connaît pas : 2, « Lanaken, CC Lanaken » ; 1, « Roeselare, De Spil », qui ne vaut qu'en compagnie."""
    if not 3 < len(l) <= 70 or not re.search(r"[A-ZÉÈ]", l) or FAUX.search(l) or BOUTON.match(l) or re.search(r"[.!?;:]\s|['’]\d\d", l) or l.count(",") > 3: return 0
    return 2 if ENDROIT.search(l) and re.search(r", (?:[A-Z]|cc\b)| - |^(?:CC|GC|cc|deSingel)\b", l) and l.count(",") <= 2 else 1 if EN_TETE.match(l) and l.count(",") <= 2 and "&" not in l else 0


def lieux(texte, positions, chez, titre="", rue=""):
    """Pour chaque séance (sa position dans le texte) : une salle (nom, lat, lon), False hors Région, « ?ligne » pour une salle inconnue, None si la page n'en dit rien.
    Et, à part, ce que la page dit pour toutes ses dates."""
    L = texte.split("\n"); deb, p = [], 0
    for l in L: deb.append(p); p += len(l) + 1
    def ligne(a):
        i = 0
        while i + 1 < len(deb) and deb[i + 1] <= a: i += 1
        return i
    S = [salle_de(l) for l in L]; ici = plat(re.sub(r",? *1[0-2]\d0\s*$", "", rue)).replace(",", "").strip()
    for i, l in enumerate(L):
        if ici and len(l) <= 110 and re.search(r"(?<!\w)" + re.escape(ici) + r"(?!\d)", plat(l).replace(",", "")): S[i] = (chez, 0, 0); continue      # son adresse à elle : c'est ici
        if S[i] is None and len(l) <= 80 and VILLE_EN_TETE.match(l) and not FAUX.search(l): S[i] = False
        if S[i] is False and any(re.match(r"^\W+$|^[a-zà-ÿ,.;]", L[k]) for k in (i - 1, i + 1) if 0 <= k < len(L)): S[i] = None      # « Mamma Mia », « , », « Waterloo »
        if S[i] and (any(re.match(r"^[,.;)](?:\s|$)", L[k]) for k in (i - 1, i + 1) if 0 <= k < len(L)) or titre and plat(l).strip() == plat(titre).strip()): S[i] = None      # « Le Brass », « , », « Le Bamp » : une phrase ; ou le titre lui-même
        if S[i] and any(CREDIT.match(L[k]) and not MURS.search(L[k]) for k in range(max(0, i - 2), i)) and not any(ETIQ.match(L[k]) for k in range(max(0, i - 2), i)): S[i] = None      # sous « Coproduction »
    I = [ligne(a) for a in positions]; ordre = sorted(set(I)); apres = {}
    for i in ordre:
        fin = min([k for k in ordre if k > i] + [i + 7, len(L)])
        k = next((k for k in range(i, fin) if S[k] is not None or k > i and inconnue(L[k])), None)
        if k is not None: apres[i] = S[k] if S[k] is not None else "?" + L[k]
    sur = [s for s in apres.values() if not isinstance(s, str) or inconnue(s[1:]) == 2]
    if len(sur) < 2: apres = {i: s for i, s in apres.items() if not isinstance(s, str) or inconnue(s[1:]) == 2}
    out = {}; sur = [s for s in apres.values() if not isinstance(s, str)]
    if apres and (sur or len(apres) >= 2) and len(apres) >= 0.34 * len(ordre):    # date, heure, salle
        out = {i: apres.get(i) for i in ordre}
    elif ordre:                                       # la salle au-dessus de ses dates
        cour = None; premier = ordre[0]
        k0 = next((k for k in range(premier - 1, max(-1, premier - 5), -1) if S[k] is not None), None)
        if k0 is not None: cour = S[k0]
        for n, i in enumerate(ordre):
            if n:
                k = next((k for k in range(i - 1, ordre[n - 1], -1) if S[k] is not None), None)
                if k is not None: cour = S[k]
            out[i] = cour
    page = None; bas = ligne(min(positions)) if positions else 0
    for i, l in enumerate(L):
        if (TOURNEE.match(l) or FIN.match(l)) and i > bas: break
        if ERRANT.match(l): page = "?" + l; break
        if ETIQ.match(l):
            k = next((k for k in range(i + 1, min(i + 4, len(L))) if S[k] is not None), None)
            if k is not None: page = S[k]; break
        if MURS.search(l):
            k = next((k for k in range(i, min(i + 3, len(L))) if S[k] is not None and (not S[k] or S[k][0] != chez)), None)
            if k is not None: page = S[k]; break
        q = phrase(l)
        if q: page = q; break
    return [out.get(i) for i in I], page


def dans_titre(t, chez):
    """« Libre Arbitre (Espace Lumen) », « Gelukkig Zijn Sessie @ GC Essegem », « Le Kings à Liège »."""
    for m in re.finditer(r"(?:@\s*|\(\s*|\s(?:à|au|aux|chez|in|bij)\s+(?:la |l['’]|les )?)([^()@]{3,60}?)\s*(?:\)|$)", t):
        k = salle_de(m.group(1))
        if k: return k
        if k is False and set(re.findall(r"[a-z]{4,}", plat(chez))) & set(re.findall(r"[a-z]{4,}", plat(t[:m.start()]))): return False
    return None


def par_adresse(lignes, la, lo, cherche, situe, chez="", metres=150, connues=()):
    """Une seule autre adresse que la sienne, dans ce que la page a en propre : [lat, lon, nom] ; None sinon."""
    vu = {}
    for i, l in enumerate(lignes[:160]):
        if len(l) > 170 or re.search(r"(?i)si[èe]ge social|billetterie|bureaux?|contact|parking|tram|bus\b|m[ée]tro", l): continue
        q = cherche(l); deb = None
        if not q:
            m = NUM_AVANT.search(l); g = situe(m.group(2).strip(), m.group(1), None) if m else None
            if g: q = (g[0], g[1], m.group(2).strip() + " " + m.group(1)); deb = m.start()
        if not q: continue
        loin = ((q[0] - la) * 111200) ** 2 + ((q[1] - lo) * 70300) ** 2 > metres ** 2
        if not loin: return None                      # son adresse à elle : c'est bien ici
        rue = re.sub(r",? *1[0-2]\d0$", "", q[2]); k = deb if deb is not None else plat(l).find(plat(rue.rsplit(" ", 1)[0])); av = l[:k] if k >= 0 else ""
        nom = next((n for n, _, a, b in list(connues) + SALLES if a is not None and ((q[0] - a) * 111200) ** 2 + ((q[1] - b) * 70300) ** 2 < 45 ** 2), "")
        for s in () if nom else (av, lignes[i - 1] if i else ""):
            s = re.sub(r"[(,:–—-]\s*$", "", s.strip()).strip(); s = re.split(r"(?i)\b(?:au|aux|à la|à l['’]|à|dans la|dans le|chez|in|bij|naar)\s+(?=[A-ZÉ])", s)[-1]; s = re.split(r"\s*[,(]\s*", s)[0].strip(" →–—-:."); s = re.sub(r"(?i)^(?:lieu|o[uù]|where|waar)\s*:?\s+", "", s)
            if 3 <= len(s) <= 44 and re.match(r"[A-ZÉÈ]", s) and not BOUTON.match(s) and not ETIQ.match(s) and not re.match(r"(?i)quand|o[uù]\b|dates?|horaires?|adresse|infos?|d[èe]s\b|[àa] partir|tout public|gratuit|prix|tarif|entr[ée]e|dur[ée]e|langue|r[ée]serv|organis|avec\b|par\b|samedi|dimanche|lundi|mardi|mercredi|jeudi|vendredi", s): nom = s; break
        vu.setdefault((round(q[0], 4), round(q[1], 4)), [q[0], q[1], nom or rue[0].upper() + rue[1:]])
    q = next(iter(vu.values())) if len(vu) == 1 else None
    return None if q and chez and (plat(q[2]) in plat(chez) or plat(chez) in plat(q[2])) else q

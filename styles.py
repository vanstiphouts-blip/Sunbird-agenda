# -*- coding: utf-8 -*-
"""Le style d'un concert : ce que la salle écrit elle-même à côté du titre (« Indie », « Musique de chambre », « POST PUNK / NEW WAVE »),
sinon ce que dit le titre, sinon ce que cette salle programme toujours. Rien quand on ne sait pas."""
import re
import unicodedata

NOMS = {"cla": "classique", "jaz": "jazz", "roc": "rock", "met": "metal", "pop": "pop, chanson", "ele": "électro", "rap": "hip-hop", "mon": "musiques du monde", "sou": "soul, blues", "exp": "expérimental"}
MOTS = [
    ("jaz", r"jazz\w*|swing|be ?bop|big band"),
    ("met", r"\w*metal|\w*hardcore|grindcore|doom|sludge|stoner"),
    ("ele", r"electro\w*|electronique|electronic\w*|techno|house|trance|drum ?(?:n|and)? ?bass|dubstep|synth ?(?:pop|wave)?|idm|club music|hardstyle|breaks?"),
    ("rap", r"hip ?hop|rap|trap|grime"),
    ("exp", r"experimental\w*|avant ?garde|noise|drone|improvis\w+|musiques? nouvelles?|new music|sound art"),
    ("cla", r"(?:musique |muziek )?(?:classique|classical(?: music)?|klassiek(?:e muziek)?)|(?:musique de )?chambre|chamber(?: music)?|kamermuziek|orchestres? (?:internationaux|symphoniques?|invites?)|symphoni\w+|(?:musique |muziek )?(?:ancienne|baroque|contemporaine)|early music|oude muziek|barok(?:muziek)?|contemporary (?:classical|music)|recitals?|lyrique|lieder|liedrecital|choral\w*|polyphoni\w+"),
    ("mon", r"global(?: music)?|world(?: music)?|(?:musiques? du )?monde|wereldmuziek|latin\w*|afro\w*|fado|flamenco|tango|balkan\w*|klezmer|reggae|dub|ska|salsa|cumbia|gnawa|tzigane|gypsy|celti\w+|trad(?:itionnel(?:le)?)?|arabo andalou\w*|bossa(?: nova)?|samba|kora|oud"),
    ("sou", r"soul|funk\w*|r ?(?:n|and|et)? ?b|blues|roots|americana|gospel|country|bluegrass"),
    ("roc", r"\w*rock\w*|\w*punk|indie|alternative|alternatif|grunge|(?:new|cold|dark) ?wave|shoegaze|psych(?:edeli\w+)?|garage|gothic|prog(?:ressive)?|emo"),
    ("pop", r"pop|\w+ ?pop|singer ?songwriters?|chansons?(?: francaise)?|variete|folk|kleinkunst"),
]
SEUL = [(k, re.compile(r"^(?:%s)$" % m)) for k, m in MOTS]
MODIF = set("vocal vocale new nu neo old free modern moderne contemporary contemporain hard heavy deep dark black death speed thrash power math acid space post art live jam jams session standards fusion trio quartet music musique musiques muziek actuelles alternatief urban organic soft slow fast raw classic southern northern desert garage belge belgian belgische francaise francais french flemish british american irish scandinavian funky habibi minimal melodic progressive industrial tribal roots songwriting instrumental instrumentale big band sud ouest".split())
TITRE = {
    "cla": re.compile(r"\b(orchest(?:ra|re|er)|orkest|philharmon\w+|symphon\w+|symfon\w+|quatuor|string quartet|kwartet|sonat\w+|concerto|concertos|cantat\w+|requiem|messe en|passion selon|baroque|barok|lieder|liederabend|recital|winterreise|bach|mozart|beethoven|brahms|schubert|schumann|chopin|debussy|ravel|mahler|tcha?ikovsk[iy]|rachmaninov\w*|vivaldi|h(?:ae|a|ä)ndel|monteverdi|puccini|bruckner|s?chostakovi?t?ch|stravinsk[iy]|prokofiev|bartok|dvorak|sibelius|haydn|liszt|satie|purcell|rameau|couperin|pergolesi|scarlatti|messiaen|mendelssohn|grieg|elgar|janacek|clavecin|viole de gambe|musique de chambre|airs? d op[e]ra|airs d'opera|cmireb|reine elisabeth|radio choir|klassiek met|concert de midi)\b"),
    "jaz": re.compile(r"\bjazz\w*|\bbig band\b|\bjam session\b"),
    "met": re.compile(r"\b(metal|metalcore|deathcore)\b"),
    "mon": re.compile(r"\b(flamenco|fado|tango|balkan|klezmer|gnawa|gip?sy|tzigane|re(?:m?b)etik\w*|samba|bossa|salsa|cumbia|reggae|choro|tarantell\w*|musique d'inspiration persane|lusophonie|do brasil)\b"),
    "ele": re.compile(r"\b(techno|house music|eurotrance|electro|dj set)\b"),
    "sou": re.compile(r"\b(blues|gospel|soul)\b"),
    "rap": re.compile(r"\b(hip ?hop|rap)\b"),
}
SALLES = {"The Music Village": "jaz", "Jazz Station": "jaz", "L'Archiduc": "jaz", "Sounds": "jaz", "Brussels Philharmonic": "cla", "Conservatoire royal de Bruxelles": "cla", "MIM, musée des instruments": "cla", "La Monnaie": "cla",
          "Muziekpublique": "mon", "Magasin 4": "roc"}


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9&/,|+·•#\s-]", " ", t)).strip(" #-•·")


def etiquette(l):
    """Une ligne qui n'est faite que de styles : ses codes, dans l'ordre. « Orchestre des Champs-Élysées » n'en est pas une."""
    if not 2 < len(l) <= 64 or re.match(r"(?i)\s*(?:©|photo|cr[ée]dit)", l): return []
    q = [x.strip() for x in re.split(r"\s*[/,|+·•]\s*|\s+-\s+", plat(l).replace("r&b", "rnb").replace("r & b", "rnb").replace("drum & bass", "drum and bass")) if x.strip()]
    if not q or len(q) > 6: return []
    out, vus = [], 0
    for x in q:
        x = re.sub(r"[-&]", " ", x); x = re.sub(r"\s+", " ", x).strip(); k = next((c for c, r in SEUL if r.match(x)), None)
        if not k:                                                      # « Experimental black metal », « Vocal jazz », « Afro latin jam » : le dernier mot connu décide
            mots = x.split()
            if len(mots) > 4 or any(m not in MODIF and not any(r.match(m) for _, r in SEUL) for m in mots): return []
            k = next((c for m in reversed(mots) for c, r in SEUL if r.match(m)), None)
            if not k: return []
        vus += 1
        if k not in out: out.append(k)
    return out if vus == len(q) else []


def lit(lignes, titre, salle, sous=""):
    """Au plus trois styles : les étiquettes de la page, sinon le titre et son sous-titre, sinon ce que la maison joue toujours."""
    k, dernier = [], None
    for i, l in enumerate(lignes):
        e = etiquette(l)
        if not e: continue
        if dernier is not None and i - dernier > 6: break                    # plus loin, c'est la fiche d'un autre groupe
        k += [x for x in e if x not in k]; dernier = i
    if k: return k[:3]
    for t in (plat(titre), plat(sous)):
        for c, r in TITRE.items():
            if t and r.search(t): return [c]
    return [SALLES[salle]] if salle in SALLES else []

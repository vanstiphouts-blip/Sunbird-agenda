# -*- coding: utf-8 -*-
"""Ce que dit la présentation d'un événement quand aucune étiquette ne le dit : le style d'un concert, et si c'en est bien un.
Bozar annonce au même endroit un récital, un film et une soirée avec une psychothérapeute ; sa page ne porte pas d'étiquette, mais elle parle
de piano, de réalisateur ou de conférence. On compte ces mots, et on ne conclut que s'ils sont nets."""
import collections
import re

STYLES = [
    ("jaz", r"jazz\w*|be-?bop"),
    ("met", r"(?:heavy|death|black|thrash|doom|power|nu|folk|speed|post)?[ -]?metal|metalcore|deathcore|hardcore|sludge|grindcore|metalband"),
    ("ele", r"[ée]lectro(?:nica|pop|nique|niques)?|electro(?:nic|nisch\w*)?|techno|(?:deep|tech|afro|melodic|progressive|acid) house|house music|(?:la|de|entre|et|,) house|trance|drum ?(?:&|and|n'?) ?bass|dubstep|eurodance|synthwave|downtempo|clubmuziek|musique de club"),
    ("rap", r"rap|rappeu[rs]\w*|rapper\w*|hip[- ]?hop|drill|boom bap|emcee"),
    ("exp", r"exp[ée]rimenta\w+|avant[- ]?garde|noise|drone|musiques? improvis[ée]es?|geïmproviseerde|electro-?acoustique|[ée]lectroacoustique|acousmatique"),
    ("cla", r"musiques? classiques?|classical (?:music|piano|pianist|composer)|klassieke (?:muziek|pianist|componist)|n[ée]o-?classi\w+|orchestre (?:symphonique|philharmonique|de chambre|national)|symphony orchestra|symfonieorkest|sonates?|symphonies?|baroque|barok\w*|philharmoni\w+|concertos?|lieder|airs d.op[ée]ra|soprano|mezzo\w*|t[ée]nor|baryton|philip glass|musique de chambre|chamber music|kamermuziek|r[ée]cital\w*|clavecin\w*|reine [ée]lisabeth|bach|mozart|beethoven|brahms|schubert|schumann|chopin|debussy|ravel|mahler|tcha[ïi]kovski|rachmaninov|vivaldi|h[aä]endel|monteverdi|puccini|verdi|chostakovitch|stravinsky|prokofiev|bart[oó]k|haydn|liszt|satie|messiaen|arvo p[äa]rt|sibelius|dvo[řr][áa]k|rameau|purcell"),
    ("mon", r"afrobeats?|afropop|afro-\w+|flamenco|fado|reggae|dancehall|dub|cumbia|salsa|ra[ïi]|gnawa|world music|wereldmuziek|musiques? du monde|musiques? traditionnelles?|balkan\w*|celti\w+|klezmer|cha[âa]bi|re[mb]*betik\w*|musique (?:marocaine|arabe|turque|persane|iranienne|br[ée]silienne|cubaine|kurde|grecque|africaine|andalouse)|bossa(?: nova)?|samba|choro|latino?s?|highlife|amapiano"),
    ("sou", r"soul|funk\w*|blues|r ?(?:&|n|'n'|and) ?b|rnb|gospel|country|americana|bluegrass|motown"),
    ("roc", r"(?:post-?|punk-?|indie-?|garage-?|hard-?|folk-?|alt-?|art-?|psych-?|math-?|pop-?|surf-?)?rock\w*|(?:post-?|electro-?)?punk\w*|indie|grunge|shoegaze|new wave|cold wave|darkwave|psych[ée]d[ée]li\w+|britpop"),
    ("pop", r"(?:synth-?|dream-?|electro-?|indie-?|dance-?|hyper-?|k-?|power-?|bedroom-?)?pop(?:ster\w*|ssong\w*|zanger\w*)?|chansons? (?:fran[çc]aise|francophone|[àa] texte)|vari[ée]t[ée](?: fran[çc]aise)?|folk|singer-?songwriter\w*|kleinkunst|nederlandstalige"),
]
STYLES = [(k, re.compile(r"(?i)(?<![\w-])(?:%s)(?![\w-])" % m)) for k, m in STYLES]
MUSIQUE = re.compile(r"(?i)(?<![\w-])(?:concerts?|musiques?|musical\w*|musicien\w*|music\w*|muziek\w*|albums?|chansons?|songs?|singer\w*|zanger\w*|chant\w*|voix|orchest\w*|pian\w+|violon\w*|guitar\w*|bands?|groupe|r[ée]cital\w*|symphoni\w*|quatuor|m[ée]lodi\w*|djs?|soprano|mezzo\w*|jazz|rock|pop|punk|folk|rap|lied\w*|op[ée]ras?|composit\w*|sonor\w*|vinyles?|soundsystem|tribute|orgue|ch[oœ]e?urs?|choir)(?![\w-])")
AUTRES = [
    ("Cinéma", re.compile(r"(?i)(?<![\w-])(?:films?|cin[ée]ma\w*|r[ée]alisateur\w*|r[ée]alisatrice\w*|cin[ée]aste\w*|documentaires?|projections?|(?:court|long|moyen)s?[- ]m[ée]trages?|screening\w*|filmmaker\w*|cin[ée]phile\w*)(?![\w-])")),
    ("Rencontre", re.compile(r"(?i)(?<![\w-])(?:conf[ée]renc\w*|d[ée]bats?|debate\w*|conversation|table ronde|talks?|lectures?|diplomat\w*|architect\w*|paysagiste|psycho\w+|philosoph\w*|essayiste|journalist\w*|histori\w*|profess\w*|scientifi\w*|[ée]crivain\w*|rabbin|cardinal|imam|religion\w*|g[ée]opoliti\w*|universit\w*|panel\w*|discussion\w*)(?![\w-])")),
    ("Danse", re.compile(r"(?i)(?<![\w-])(?:danseu\w*|chor[ée]graph\w*|dancers?|la danse|dance(?:s| piece| technique\w*)?)(?![\w-])")),
    ("Famille", re.compile(r"(?i)(?<![\w-])(?:familles?|enfants?|petits|kids|children|kinderen|gezin\w*)(?![\w-])")),
    ("Humour", re.compile(r"(?i)(?<![\w-])(?:humoriste\w*|stand-?up|one[- ](?:wo)?man[- ]show|humour|comedian\w*)(?![\w-])")),
]
FILM = re.compile(r"(?i)(?<![\w-])(?:film|documentaire|r[ée]alis[ée]e? par|r[ée]alisat\w+|cin[ée]aste|(?:court|long)[- ]m[ée]trage)(?![\w-])")
RIEN = re.compile(r"(?i)installations? (?:sonore|immersive)|haut-parleurs?|terrain de jeu|r[ée]alit[ée] virtuelle")


def style(t):
    """Un style, deux s'ils se valent, aucun si le texte n'en dit pas assez."""
    if RIEN.search(t): return []
    n = collections.Counter()
    for k, r in STYLES:
        for m in r.finditer(t[:2600]): n[k] += 2 if m.start() < 500 else 1 if m.start() < 1500 else .5
    l = n.most_common(3)
    if not l or l[0][1] < 2: return []
    return [k for k, v in l if v >= max(2, l[0][1] * .6)][:2]


def nature(t, defaut):
    """« Concert » n'était que le genre habituel de la maison : le texte parle-t-il de musique ?"""
    t = t[:2600]; mus = len({m.group(0).lower() for m in MUSIQUE.finditer(t)}); film = len({m.group(0).lower() for m in AUTRES[0][1].finditer(t)})
    if film >= 3 and film > mus and FILM.search(t[:700]): return "Cinéma"      # un film sur un concours de piano parle beaucoup de piano
    if mus > 1: return defaut
    l = sorted(((len({m.group(0).lower() for m in r.finditer(t)}), k) for k, r in AUTRES), reverse=True)
    return l[0][1] if l[0][0] >= 2 and l[0][0] > mus and l[0][0] > l[1][0] - (0 if l[0][0] > 2 else 1) else defaut


AUTOUR = [
    ("Visite", re.compile(r"(?i)visites? (?:guid|cont[ée]e|comment|libre|nocturne|en langue|combin|gratuite)|rondleiding|guided tour|\bfree guide|m[ée]diation|parcours guid")),
    ("Atelier", re.compile(r"(?i)\bateliers?\b|\bworkshops?\b|\bstages?\b|\binitiation|\bmaster-?class")),
    ("Concert", re.compile(r"(?i)\br[ée]cital|\bconcert")),
    ("Cinéma", re.compile(r"(?i)\bprojections?\b|\bscreening|\bciné-?club|\bfilm\b")),
    ("Rencontre", re.compile(r"(?i)conf[ée]rence|\brencontres?\b|\bd[ée]bat|\blectures?\b|\btalks?\b|colloque|arpentage|symposium|table ronde|lezing|conversation|discussion|en dialogue")),
]


def autour(titre, lignes, defaut):
    """Ce qui se passe autour d'une exposition, un jour et à une heure : une visite, un atelier, une rencontre. Le titre d'abord, puis les courtes lignes qui l'entourent."""
    for t in [titre] + sorted((l for l in lignes if l != titre), key=len):
        for k, r in AUTOUR:
            if r.search(t): return k
    return defaut


def corps(lignes):
    """La présentation : les phrases, pas les menus ni les boutons."""
    return " ".join(x for x in lignes if len(x) > 45 or re.search(r"[.!?»]$", x))

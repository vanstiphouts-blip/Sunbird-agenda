# -*- coding: utf-8 -*-
"""Ce qui vient d'ouvrir, ce qui a disparu : la liste officielle de l'AFSCA, relue quand elle change.

Tout ce qui sert à boire ou à manger s'inscrit à l'Agence fédérale pour la sécurité de la chaîne alimentaire. Elle publie chaque semaine la liste des
opérateurs actifs (données ouvertes, CC BY 4.0) : des numéros d'unité, sans nom ni adresse. Ce script garde les unités horeca de la Région et regarde :

- une unité nouvelle : son nom et son adresse sont demandés une fois à la recherche publique de l'agence (fhr.favv-afsca.be, que robots.txt ouvre), une
  question à la fois, quarante par nuit au plus. Un nom de société, de personne, un snack, une cantine n'entrent pas dans l'app : on ne devine pas une enseigne ;
- une unité absente de deux listes de suite : le lieu a fermé, ou changé d'exploitant.

Rien de tout cela ne porte la note d'hygiène : l'app la demande à l'agence quand on veut la lire.

    python3 horeca.py               relève, si la liste a changé, et traite la file
    python3 horeca.py --essai       vérifie les règles, sans réseau
Écrit horeca.json (ce que etablissements.py joint aux fiches de la nuit) et horeca_unites.json.gz (la mémoire).
"""
import csv
import datetime
import email.utils
import gzip
import html
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import adresse

ICI = os.path.dirname(os.path.abspath(__file__))
LISTE = "https://www.static.favv.be/bo-documents/inter_actieve_actoren_FR.csv"
RECH = "https://fhr.favv-afsca.be/fr"
UA = {"User-Agent": "SunbirdBot/1.0 (+https://github.com/vanstiphouts-blip/sunbird-agenda)", "Accept-Language": "fr"}
CP = {"1000", "1020", "1030", "1040", "1050", "1060", "1070", "1080", "1081", "1082", "1083", "1090", "1120", "1130", "1140", "1150", "1160", "1170", "1180", "1190", "1200", "1210"}
ACT = {"918": "r", "881": "b", "697": "p", "838": "f", "745": "t"}      # restaurant, débit de boisson, pita, friterie, traiteur
RECENT, PAR_NUIT, ESSAIS, GARDE = 130, 40, 4, 300                        # jours ; questions par nuit ; nuits d'essai par unité ; jours de mémoire
SOURCE = "Agence fédérale pour la sécurité de la chaîne alimentaire (AFSCA), opérateurs actifs, CC BY 4.0"

plat = lambda s: re.sub(r"[^a-z0-9]+", " ", "".join(c for c in unicodedata.normalize("NFD", (s or "").lower().replace("œ", "oe")) if unicodedata.category(c) != "Mn")).strip()
court = lambda s: plat(s).replace(" ", "")


# ----- les noms -----
FORME = re.compile(r"\b(srl|sprl|bvba|bv|nv|sa|snc|scs|scomm|commv|vof|asbl|vzw|aisbl|sc|scrl|cv|cvba)\b")
SOCIETE = re.compile(r"\b(srl|sprl|bvba|bv|nv|snc|scs|scomm|commv|vof|asbl|vzw|aisbl|scrl|cvba|groupe?|group\d+|holding|invest\w*|services?|company|companies|concepts?|projects?|management|trading|capital|partners?|agency|studios?|consult\w*|events?|solutions?|enterprises?|entreprises?|international|corporation|corp|imports?|exports?|logisti\w*|retail|trade|belgium|belgique|brands?|global|development|properties|immo\w*|horeca|lab|labs|production|cars?|shop|store|market|tours|travel|agence|gestion|exploitation|operations?|food|foods|cie|co)\b")
AILLEURS = re.compile(r"\b(snack\w*|kebabs?|kebap|doner|donerci|pita|shawarma|shoarma|chawarma|tacos?|crousty|frit\w*|sandwich\w*|chicken|poulets?|kfc|mcdonald\w*|burger king|quick|nuggets|traiteurs?|catering|cantines?|kantine|refter|ecoles?|school|creche|hopital|ziekenhuis|clinique|kliniek|rusthuis|repos|hotels?|hostels?|b b|cine\w*|padel|fitness|gym|sports?|clubs?|scouts?|paroiss\w*|cuisine de|boucherie|slagerij|boulangeries?|bakkerij|patisseries?|supermarches?|carrefour|delhaize|colruyt|aldi|lidl|night|alimentations?|epiceries?|superettes?|stations?|total|esso|shell|aide|section locale|ambulants?|foodtruck|truck|livraisons?|delivery|takeaway|dark kitchen|ceramique|coiffure|barber|nails?|pharma\w*|librairie|casino|bingo|jeux|games?|bowling|billard)\b")
METIER = re.compile(r"\b(bar|bars|cafes?|coffees?|koffie|espresso|resto|restaurants?|brasserie|bistrots?|bistros?|tavernes?|taverna|pizz\w*|trattoria|osteria|ristorante|locanda|lounge|kitchen|cuisines?|sushi|ramen|izakaya|wok|grill|brunch|bakery|gelat\w*|glaciers?|glaces?|tea|the|pub|tapas|cantina|bodega|estaminet|buvette|cave a vin|vins?|wine|cocktails?|churrasqueira|padaria|bagels?|pancakes?|creperie|crepes?|waffles?|patio|table|tablée|saveurs?|couscous|tajines?|mezze|dumplings?|noodles?|pho|banh mi|curry|tandoor\w*|thai|bouillon)\b")
PETITS = {"de", "du", "des", "la", "le", "les", "et", "à", "au", "aux", "en", "sur", "of", "the", "and", "van", "der", "den", "het", "di", "da", "do", "del", "della", "y", "e", "by", "x"}


def beau(nom):
    """« SINA SAINTE CATHERINE » → « Sina Sainte Catherine ». Un nom déjà écrit avec soin ne bouge pas."""
    s = re.sub(r"\s+", " ", (nom or "").replace("’", "'")).strip(" .,;-")
    s = re.sub(r"(?i)[\s,]+(srl|sprl|bvba|bv|nv|sa|snc|scs|asbl|vzw)\.?$", "", s)
    if not re.search(r"[a-zà-ÿ]", s) or not re.search(r"[A-ZÀ-Ý]", s):
        def mot(m):
            w = m.group(0).lower(); k = m.start()
            if k and w in PETITS: return w
            return re.sub(r"(^|[-'])([a-zà-ÿ])", lambda q: q.group(1) + (q.group(2).upper() if q.group(1) != "'" or len(w) - q.start(2) > 2 else q.group(2)), w)
        s = re.sub(r"[^\s]+", mot, s)
        s = re.sub(r"(?<!\S)([DLdl])'(\w)", lambda q: (q.group(1).lower() if q.start() else q.group(1).upper()) + "'" + q.group(2).upper(), s)
    return s


def enseigne(nom, societe, genres):
    """Le nom à montrer, ou None quand rien ne dit que c'est celui de la porte : nom de société ou de personne, snack, cantine."""
    p, q = plat(nom), plat(societe); g = set(genres)
    if len(court(nom)) < 3 or not g & {"r", "b"} or g & {"p", "f"}: return None
    if "," in nom and re.fullmatch(r"[^\d,]+, ?[^\d,]+", nom) and set(p.split()) <= set(q.split()) | {""}: return None      # « Mallinnus, Jawad »
    if q and set(p.split()) == set(q.split()) and "," in (societe or ""): return None                                          # « Yu Yulong », exploité par « Yu, Yulong »
    if SOCIETE.search(p) or AILLEURS.search(p): return None
    if re.search(r"\d{3,}|\d$", p) and not re.search(r"\b(le|la|au|du|bar|cafe|passage|numero|no) \d+$", p): return None
    if not re.search(r"[aeiouy]", p) or re.fullmatch(r"[a-z]{1,3}( [a-z]{1,2})*", p): return None                              # un sigle
    f = lambda s: re.sub(r"\s+", " ", FORME.sub(" ", s)).strip()
    if f(p) == f(q) and not METIER.search(p): return None                                                                       # la société et le lieu portent le même nom, et rien ne dit que c'est l'enseigne
    return beau(nom)


def genre(nom, genres):
    p = plat(nom)
    if re.search(r"\b(glacier|glaces?|gelat\w*|ice cream|ijs\w*)\b", p): return "Glacier"
    if re.search(r"\b(coffees?|koffie\w*|espresso|padaria|bakery|tea|the|brunch|bagels?|pancakes?|gaufres?|waffles?|salon de the)\b", p): return "Café"
    if re.search(r"\b(resto|restaurants?|brasserie|bistrots?|pizz\w*|trattoria|osteria|ristorante|sushi|ramen|grill|kitchen|cuisines?|table)\b", p): return "Restaurant"
    if re.search(r"\b(bars?|pub|lounge|cocktails?|tavernes?|estaminet|buvette|wine|vins?)\b", p) or "r" not in genres: return "Bar"
    if re.search(r"\bcafes?\b", p): return "Café"
    return "Restaurant"


# ----- les adresses -----
def rue_num(s):
    m = re.match(r"^\s*(.*?)[\s,]+(\d+)", (s or "").split(", 1")[0]); return (m.group(1), int(m.group(2))) if m else (None, None)


def porte(ad):
    """« Chée de Waterloo 181, 1060 Saint-Gilles » → « 1060|chaussee de waterloo|181 » : la même porte, quelle que soit la façon de l'écrire."""
    cp = re.search(r"\b(1[0-2]\d\d)\b(?!.*\b1[0-2]\d\d\b)", ad or ""); r, n = rue_num(ad)
    if not cp or not r: return ""
    r = plat(r); r = re.sub(r"^(?:av|ave)\b", "avenue", r); r = re.sub(r"^(?:bd|bld|blvd|boul)\b", "boulevard", r); r = re.sub(r"^(?:ch|chee|chau|chauss)\b", "chaussee", r); r = re.sub(r"^pl\b", "place", r); r = re.sub(r"\bst\b", "saint", r); r = re.sub(r"\bste\b", "sainte", r)
    return cp.group(1) + "|" + r + "|" + str(n)


def situe(rue, cp):
    r, n = rue_num(rue)
    if not r: return None
    for z in dict.fromkeys([r, re.sub(r"(?i)^ch(?:ée|ee|au|auss)?\.? ", "Chaussée ", r), re.sub(r"(?i)^pl\.? ", "Place ", r), re.sub(r"(?i)\bst[. -]", "Saint-", r), re.sub(r"(?i)\bste[. -]", "Sainte-", r)]):
        g = adresse.situe(z, n, cp)
        if g: return g
    return None


# ----- le réseau : une demande à la fois, et on s'arrête au premier refus -----
class Refus(Exception): pass


def demande(url):
    for e in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r: t = r.read().decode("utf-8", "replace")
            time.sleep(1.4); return t
        except urllib.error.HTTPError as x:
            if x.code in (401, 403, 429): raise Refus(x.code)
            time.sleep(15)
        except Exception: time.sleep(15)
    return ""


RESULTAT = re.compile(r'<a href="/fr/operator/([0-9a-f-]{36})#nav"[^>]*fhr-establishment-result"><div[^>]*><strong>(.*?)</strong><address[^>]*>(.*?)<br>\s*(.*?)</address>', re.S)
net = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def lit_recherche(t):
    l = [tuple(net(x) for x in m) for m in RESULTAT.findall(t)]; return l[0] if len(l) == 1 else None


def lit_societe(t):
    x = re.sub(r"(\| ?)+", "|", re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "|", t)))); m = re.search(r"Est un établissement de\|([^|]+)", x); return m.group(1).strip() if m else ""


def fiche(u):
    """{ g, n, rue, cp, ville, soc } ou None."""
    f = lit_recherche(demande(RECH + "?" + urllib.parse.urlencode({"q": u, "location": "off"})))
    if not f: return None
    cp = re.match(r"\d{4}", f[3]); return {"g": f[0], "n": f[1], "rue": f[2], "cp": cp.group(0) if cp else "", "ville": f[3][5:].split("/")[0], "soc": lit_societe(demande(RECH + "/operator/" + f[0]))}


# ----- la liste -----
def lit_liste(lignes):
    """{ unité : [genres, première inscription] } et la date de la liste."""
    U, le = {}, ""
    for r in csv.reader(lignes):
        if len(r) < 20 or r[14] not in CP or r[2] not in ACT: continue
        d = r[18][:10].replace("/", "-"); le = max(le, r[19][:10].replace("/", "-")); q = U.setdefault(r[0], ["", d]); q[1] = min(q[1], d)
        if ACT[r[2]] not in q[0]: q[0] = "".join(sorted(q[0] + ACT[r[2]]))
    return U, le


def telecharge(lm):
    """La liste si elle a changé depuis `lm` (l'en-tête Last-Modified), sinon None. Cent mégaoctets, lus au fil de l'eau."""
    with urllib.request.urlopen(urllib.request.Request(LISTE, headers=UA, method="HEAD"), timeout=60) as r: neuf = r.headers.get("Last-Modified") or ""
    if neuf and neuf == lm: return None, lm
    with urllib.request.urlopen(urllib.request.Request(LISTE, headers=UA), timeout=300) as r: return lit_liste(io.TextIOWrapper(r, encoding="cp1252", errors="replace", newline="")), neuf


def suit(H, M, U, le):
    """Compare la liste du jour à la mémoire M { unité : [genres, inscription, absente depuis] }. Vrai si elle est acceptée."""
    if le <= (H.get("le") or ""): print("liste du", le, ": déjà lue"); return False
    ici = [u for u, q in M.items() if not q[2]]
    if len(U) < len(ici) * .93 or len(U) > len(ici) * 1.12: print("liste suspecte :", len(U), "unités pour", len(ici), "connues ; refusée"); return False
    file, partis, n = H.setdefault("file", {}), H.setdefault("partis", {}), [0, 0, 0]; bord = (datetime.date.fromisoformat(le) - datetime.timedelta(days=RECENT)).isoformat()
    for u, (g, d) in U.items():
        if u not in M:
            n[0] += 1
            if d >= bord: file[u] = 0
        elif M[u][2]: n[1] += 1
        M[u] = [g, min(d, M[u][1]) if u in M else d, ""]; partis.pop(u, None)
    for u, q in M.items():
        if u in U: continue
        if not q[2]: q[2] = le; n[2] += 1; file.pop(u, None)
        elif (datetime.date.fromisoformat(le) - datetime.date.fromisoformat(q[2])).days >= 5: partis[u] = q[2]      # absente de deux listes de suite
    H["le"] = le; vieux = (datetime.date.fromisoformat(le) - datetime.timedelta(days=GARDE)).isoformat()
    for k in ("neuf", "autres"): H[k] = [q for q in H.get(k) or [] if q["f"] >= vieux and not (q["i"][1:] in M and M[q["i"][1:]][2])]
    print("liste du", le, ":", len(U), "unités,", n[0], "nouvelles,", n[1], "revenues,", n[2], "absentes ;", len(partis), "parties,", len(file), "à demander"); return True


def range_(H, M, u, f, jour):
    """Une unité dont on connaît la fiche : dans `neuf` si son nom peut se montrer, sinon dans `autres` (qui dit seulement qu'une porte a changé de mains)."""
    g, d = M[u][0], M[u][1]; po = porte(f["rue"] + ", " + f["cp"]); q = {"i": "b" + u, "f": d, "g": f["g"], "po": po}; nom = enseigne(f["n"], f["soc"], g); ou = situe(f["rue"], f["cp"]) if nom else None
    if nom and ou:
        r, no = rue_num(f["rue"]); H["neuf"].append({**q, "n": nom[:80], "k": genre(nom, g), "la": ou[0], "lo": ou[1], "ad": beau(r) + " " + str(no) + ", " + f["cp"], "d": jour}); return "neuf"
    personne = "," in f["n"] or "," in f["soc"] and set(plat(f["n"]).split()) == set(plat(f["soc"]).split()); H["autres"].append({**q, "n": "" if personne else beau(f["n"])[:80]}); return "autres"


def traite(H, M, jour, chercher=fiche):
    n = {"neuf": 0, "autres": 0, "rien": 0}
    for u in sorted(H["file"], key=lambda u: M[u][1], reverse=True)[:PAR_NUIT]:
        try: f = chercher(u)
        except Refus as x: print("refus", x, ": on s'arrête là"); break
        if f: n[range_(H, M, u, f, jour)] += 1; del H["file"][u]
        else:
            H["file"][u] += 1; n["rien"] += 1
            if H["file"][u] >= ESSAIS: del H["file"][u]
    if sum(n.values()): print("demandées :", n, "; restent", len(H["file"]))


# ----- ce que les fiches de la nuit en reprennent -----
def ajoute(r, socle, H):
    """Joint à r (etablissements.compare) les nouvelles adresses, les reprises et les départs, pour les versions de l'app dont le socle les connaît."""
    if not H or "unites" not in socle: return r
    U, portes = socle["unites"], socle["portes"]; V = {i: (b[0], b[1], court(b[2])) for i, b in socle["v"].items()}; V.update({b[0]: (b[2], b[3], court(b[1])) for b in socle["bce"]}); de = {}
    for u, i in U.items(): de.setdefault(i, []).append(u)
    loin = lambda a, b: (((a[0] - b[0]) * 111250) ** 2 + ((a[1] - b[1]) * 70300) ** 2) ** .5; rep, repris, rad, neuf = {}, {}, {}, []
    parti = lambda i: bool(de.get(i)) and all(u in H["partis"] or u in H.get("absents", {}) for u in de[i])
    for q in H["neuf"] + H["autres"]:
        u, nom = q["i"][1:], court(q.get("n"))
        if u in U or q["i"] in V: continue                              # déjà livré avec l'app
        voisins = [i for i, _ in portes.get(q["po"], [])]
        if "la" in q: voisins += [i for i, (la, lo, n) in V.items() if n == nom and abs(la - q["la"]) < 6e-4 and loin((la, lo), (q["la"], q["lo"])) < 60 and i not in voisins]
        meme = [i for i in voisins if nom and (nom in V[i][2] or V[i][2] in nom) and min(len(nom), len(V[i][2])) > 3] if voisins else []
        if meme: rep[meme[0]] = [q["f"], q["g"]]; continue             # le même lieu, un autre exploitant
        for i in voisins:
            if q.get("n") and (parti(i) or i not in de) and len(voisins) == 1: repris[i] = [q["n"], q["f"], q["g"]]
        if "la" not in q: continue
        o = next((z for z in r["neuf"] if court(z["n"]) == nom and loin((z["la"], z["lo"]), (q["la"], q["lo"])) < 80), None)      # OpenStreetMap le connaît déjà aussi
        if o: o["f"], o["g"] = q["f"], q["g"]
        else: neuf.append({k: q[k] for k in ("i", "n", "k", "la", "lo", "ad", "d", "f", "g")})
    for u, j in H["partis"].items():
        i = U.get(u) or ("b" + u if "b" + u in V else "")
        if i and i not in rep and i not in repris and i not in r["fin"] and all(z in H["partis"] for z in de.get(i, [u])): rad[i] = j
    r["neuf"] = sorted(r["neuf"] + neuf, key=lambda q: (q["d"], q["i"]), reverse=True); r["rep"], r["repris"], r["rad"], r["af"] = rep, repris, dict(sorted(rad.items())), H["le"]; return r


def charge():
    try: H = json.load(open(os.path.join(ICI, "horeca.json"), encoding="utf-8"))
    except Exception: H = {}
    try: M = json.loads(gzip.open(os.path.join(ICI, "horeca_unites.json.gz")).read())
    except Exception: M = {}
    for k, v in (("neuf", []), ("autres", []), ("partis", {}), ("file", {})): H.setdefault(k, v)
    return H, M


def sauve(H, M):
    H["source"] = SOURCE; H["absents"] = {u: q[2] for u, q in M.items() if q[2]}
    json.dump(H, open(os.path.join(ICI, "horeca.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    open(os.path.join(ICI, "horeca_unites.json.gz"), "wb").write(gzip.compress(json.dumps(dict(sorted(M.items())), separators=(",", ":")).encode(), 9, mtime=0))


def main():
    H, M = charge(); jour = datetime.datetime.now(datetime.timezone.utc).date().isoformat(); avant = json.dumps([H, M], sort_keys=True)
    if not M: print("pas de mémoire : rien à comparer"); return
    try:
        q, lm = telecharge(H.get("lm"))
        if q is None: print("la liste n'a pas changé depuis", H.get("le"))
        elif suit(H, M, *q) or q[1] == H.get("le"): H["lm"] = lm
    except Exception as x: print("liste injoignable :", type(x).__name__, str(x)[:90])
    traite(H, M, jour)
    if json.dumps([H, M], sort_keys=True) != avant: sauve(H, M)
    print(len(H["neuf"]), "adresses nouvelles,", len(H["autres"]), "portes reprises sans enseigne connue,", len(H["partis"]), "unités parties")


def essai():
    fautes = 0
    def dit(ok, t, x=""):
        nonlocal fautes; fautes += not ok; print("ok  " if ok else "FAUX", t, "" if ok else x)
    OUI = [("VICTOR BAR", "VICTOR BAR", "b", "Victor Bar", "Bar"), ("INDIAN FOOD STORY", "Mr.Tandoor", "r", None, ""), ("AMORE", "Ibrahim, Amr", "r", "Amore", "Restaurant"), ("BRASSERIE CHARLES QUINT", "Brasserie Charles Quint", "r", "Brasserie Charles Quint", "Restaurant"), ("Giannino", "GABBIANI", "r", "Giannino", "Restaurant"),
           ("Les Burgers de Nat", "Curcio, Natalina", "r", "Les Burgers de Nat", "Restaurant"), ("FLAMINGO", "Northend", "r", "Flamingo", "Restaurant"), ("Capuche", "Charles de la Brousse, Stéphanie", "br", "Capuche", "Restaurant"), ("LONDON LOUNGE", "LONDON LOUNGE", "br", "London Lounge", "Bar"), ("Cafe patrie", "LITTLE SICILY", "b", "Cafe patrie", "Bar"), ("Les palmiers", "MAKARIM", "r", "Les palmiers", "Restaurant"),
           ("Passage 48", "YAMS GROUP", "r", "Passage 48", "Restaurant"), ("STOKE COFFEE", "X", "r", "Stoke Coffee", "Café"), ("CHEZ L'ONCLE", "Dupont SRL", "r", "Chez l'Oncle", "Restaurant"), ("O'FIKA", "Zed", "r", "O'Fika", "Restaurant")]
    NON = [("Crousty Games Ganshoren", "Crousty Games Ganshoren", "r"), ("AZAMI GROUP", "AZAMI GROUP", "r"), ("KATY 12", "KATY 12", "r"), ("SAJALUX", "SAJALUX", "r"), ("Roasty Chicken", "MINORES", "r"), ("Food et Cie", "Afandomi, Zorovi", "r"), ("TREGUSTO", "LARMARBI", "fp"), ("APOLLO CARS N°1", "APOLLO SHOP", "r"), ("AL MUJIB", "AL MUJIB", "r"), ("TKS FLAVOR & EVENTS", "TKS FLAVOR & EVENTS", "r"), ("MADINA FOOD", "ABCHIR", "r"),
           ("Mallinnus, Jawad", "Mallinnus, Jawad", "b"), ("Theodor Snack", "Brasoveanu, Constantin", "p"), ("EGOISTE SHOP", "Marinov, Yuliyan", "br"), ("RYLE STREET FOOD", "Lassue, Sébastien", "r"), ("SNACK TURKO", "HG TOURS & TRAVEL", "r"), ("KOTKU", "KOTKU", "r"), ("Yu Yulong", "Yu, Yulong", "r"), ("YEH MANAGEMENT", "YEH MANAGEMENT", "r"), ("Nandès Céramique", "Fernandes Zacarias, Valdirene", "b"), ("KN BV", "KN BV", "r"), ("Y.C.G.M", "Autre", "r"), ("315 LOUISE HOTEL", "Autre", "r"), ("GENERATION 80-90", "Autre", "r")]
    for n, s, g, veut, k in OUI: r = enseigne(n, s, g); dit(r == veut and (r is None or genre(r, g) == k), "nom « %s » → %s" % (n, veut), (r, r and genre(r, g)))
    for n, s, g in NON: dit(enseigne(n, s, g) is None, "pas une enseigne : « %s »" % n, enseigne(n, s, g))
    dit(porte("Chée de Waterloo 181, 1060 Saint-Gilles") == porte("Chaussée de Waterloo 181B, 1060 Bruxelles") == "1060|chaussee de waterloo|181", "la même porte", porte("Chée de Waterloo 181, 1060 Saint-Gilles")); dit(porte("Boulevard du 9 Novembre, 1000 Bruxelles") != "", "une rue avec un nombre"); dit(porte("Parc de Forest, 1190 Forest") == "", "sans numéro, pas de porte", porte("Parc de Forest, 1190 Forest"))
    dit(situe("Chée de Waterloo 181", "1060") is not None, "l'adresse se situe")
    l = lambda u, p, d, cp="1050", le="2026/12/28": ",".join('"%s"' % x for x in [u, "1", p, "", "", "", "", "", "", "", "", "", "", "", cp, "", "", "", d + " 00:00:00", le + " 04:26:37"])
    base = [l(str(2000000000 + k), "918", "2020/01/01", le="2026/12/21") for k in range(100)]; U0, le0 = lit_liste(base); M = {u: [g, d, ""] for u, (g, d) in U0.items()}; H = {"le": le0, "neuf": [], "autres": [], "partis": {}, "file": {}}
    dit(len(U0) == 100 and le0 == "2026-12-21", "la liste se lit"); dit(not suit(H, M, U0, le0), "la même liste ne compte pas deux fois")
    U1, le1 = lit_liste([l(str(2000000000 + k), "918", "2020/01/01") for k in range(1, 100)] + [l("2111111111", "918", "2026/12/22"), l("2111111111", "745", "2026/12/22"), l("2111111112", "918", "2015/05/05"), l("2111111113", "918", "2026/12/20"), l("2999999999", "918", "2026/12/22", cp="4000")]); dit(suit(H, M, U1, le1) and set(H["file"]) == {"2111111111", "2111111113"} and M["2000000000"][2] == "2026-12-28" and not H["partis"], "une nouvelle, une absente", H)
    F = {"2111111111": {"g": "11111111-1111-1111-1111-111111111111", "n": "CHEZ L'ESSAI", "rue": "Rue Neuve 1", "cp": "1000", "ville": "Bruxelles", "soc": "Dupont SRL"}, "2111111113": {"g": "11111111-1111-1111-1111-111111111113", "n": "KOTKU", "rue": "Chée de Waterloo 181", "cp": "1060", "ville": "Saint-Gilles", "soc": "KOTKU"}}
    traite(H, M, "2026-12-29", F.get); dit(len(H["neuf"]) == 1 and H["neuf"][0]["n"] == "Chez l'Essai" and H["neuf"][0]["ad"] == "Rue Neuve 1, 1000" and len(H["autres"]) == 1 and not H["file"], "une enseigne, une société", H)
    U2, le2 = lit_liste([x.replace("2026/12/28", "2027/01/04") for x in [l(str(2000000000 + k), "918", "2020/01/01") for k in range(1, 100)] + [l("2111111111", "918", "2026/12/22"), l("2111111112", "918", "2015/05/05"), l("2111111113", "918", "2026/12/20")]]); suit(H, M, U2, le2); dit(H["partis"] == {"2000000000": "2026-12-28"}, "absente deux fois : partie", H["partis"])
    H["absents"] = {u: q[2] for u, q in M.items() if q[2]}
    S = {"v": {"n1": [50.84, 4.35, "Vieux Lieu"], "n2": [50.83, 4.34, "Bar du Coin"]}, "bce": [["b2000000050", "Café Cinquante", 50.82, 4.33]], "unites": {"2000000000": "n1", "2000000050": "b2000000050"}, "portes": {"1060|chaussee de waterloo|181": [["n2", "Bar du Coin"]]}}
    r = ajoute({"neuf": [], "fin": {}, "chg": {}}, S, H); dit(r["rad"] == {"n1": "2026-12-28"} and [q["n"] for q in r["neuf"]] == ["Chez l'Essai"] and r["repris"] == {"n2": ["Kotku", "2026-12-20", F["2111111113"]["g"]]} and r["af"] == "2027-01-04", "les fiches de la nuit", r)
    S["portes"]["1000|rue neuve|1"] = [["n2", "L'Essai"]]; S["v"]["n2"][2] = "L'Essai"; r = ajoute({"neuf": [], "fin": {}, "chg": {}}, S, H); dit("n2" in r["rep"] and not r["neuf"], "le même nom à la même porte : un autre exploitant", r)
    r = ajoute({"neuf": [{"i": "n9", "n": "Chez l'essai", "la": H["neuf"][0]["la"], "lo": H["neuf"][0]["lo"], "d": "2027-01-01"}], "fin": {}, "chg": {}}, {**S, "portes": {}, "v": {}}, H); dit(len(r["neuf"]) == 1 and r["neuf"][0]["f"] == "2026-12-22", "OpenStreetMap le connaît aussi : une seule fiche", r["neuf"])
    r = ajoute({"neuf": [], "fin": {}}, {"v": {}, "bce": []}, H); dit("rad" not in r, "une ancienne version de l'app ne reçoit rien de plus", r)
    dit(not suit(H, M, dict(list(U2.items())[:60]), "2027-01-11"), "une liste tronquée est refusée")
    U3, le3 = lit_liste([x.replace("2026/12/28", "2027/01/12") for x in [l(str(2000000000 + k), "918", "2020/01/01") for k in range(100)]]); suit(H, M, U3, le3); dit("2000000000" not in H["partis"] and not M["2000000000"][2], "une unité qui revient", H["partis"])
    print("fautes :", fautes); sys.exit(1 if fautes else 0)


if __name__ == "__main__":
    essai() if "--essai" in sys.argv else main()

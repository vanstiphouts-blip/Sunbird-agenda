#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Récolte de l'agenda culturel bruxellois, fiche par fiche.

L'agrégateur ne lisait que les salles qui publient du schema.org, et le relevé au navigateur ne
lisait que les pages de liste : ni l'heure, ni le vrai titre, ni la fin d'une exposition. Presque
toutes les salles ont pourtant une page par événement, livrée en HTML, où tout est écrit. Celui-ci
la lit : adresse de la liste -> adresses des fiches -> titre, séances avec leur heure, genre, prix.

Ce qu'il s'interdit : visiter une adresse que robots.txt refuse, contourner un refus, un défi
anti-robot ou une page de vérification, aller plus vite qu'une requête par seconde et par site,
recopier descriptions et images. Il s'annonce avec un agent qui porte l'adresse du dépôt.

    python3 recolte.py                       # toutes les salles -> recolte.json
    python3 recolte.py --lieu "Fuse" --voir  # une seule, en montrant ce qui est lu
"""
import argparse
import bmusees
import communes
import ou
import presentation
import suite
import styles
import tarifs
import collections
import concurrent.futures as cf
import datetime as dt
import gzip
import html as _html
import io
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

import lxml.html

from adresse import cherche, situe
from dates import annee, archive, datees, heure_seule, periode_dite, sans_accent, seances
from dates import MOIS as MOIS_

ICI = os.path.dirname(os.path.abspath(__file__))
UA = "sunbird-agenda/1.0 (agenda pour l'app Sunbird; https://github.com/vanstiphouts-blip/sunbird-agenda)"
HORIZON = 120
PAUSE = 1.0
CACHE = os.path.join(ICI, "fiches_cache.json")

SALLES = []                                        # (nom, motif, lat, lon) : où joue-t-on vraiment ?

# ------------------------------------------------------------------ réseau
_rob, _der, _verrou, _vh = {}, {}, threading.Lock(), {}


def _brut(url, taille=4000000):
    q = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "fr-BE,fr;q=0.9,nl;q=0.6,en;q=0.5", "Accept-Encoding": "gzip",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.9,*/*;q=0.8"})
    with urllib.request.urlopen(q, timeout=30) as f:
        b = f.read(taille)
        if f.headers.get("Content-Encoding") == "gzip":
            try: b = gzip.decompress(b)
            except Exception: b = gzip.GzipFile(fileobj=io.BytesIO(b)).read()
        return f.getcode(), f.geturl(), b.decode(f.headers.get_content_charset() or "utf-8", "replace")


def permis(url):
    p = urllib.parse.urlparse(url); r = p.scheme + "://" + p.netloc
    if r not in _rob:
        v = None
        try:
            v = urllib.robotparser.RobotFileParser(); v.parse(_brut(r + "/robots.txt", 400000)[2].splitlines())
        except urllib.error.HTTPError as e: v = "non" if e.code in (401, 403) else None
        except Exception: v = None
        _rob[r] = v
    v = _rob[r]
    return True if v is None else False if v == "non" else v.can_fetch(UA, url)


def allure(url):
    """Le temps à laisser entre deux lectures : une seconde, ou ce que robots.txt demande (« Crawl-delay: 10 »)."""
    p = urllib.parse.urlparse(url); v = _rob.get(p.scheme + "://" + p.netloc)
    try: d = float(v.crawl_delay(UA) or 0) if v and v != "non" else 0
    except Exception: d = 0
    return max(PAUSE, min(20, d))


def ascii_(u):
    """« /activité/zen » : une adresse ne voyage qu'en ASCII ; sans cela la page n'était jamais ouverte."""
    return urllib.parse.quote(u, safe="%/:=&?~#+!$,;'@()*[]")


def lire(url):
    """(code, adresse finale, page). -1 : robots.txt l'interdit. -2 : la page est un défi anti-robot."""
    if not permis(url): return -1, url, ""
    h = urllib.parse.urlparse(url).netloc
    with _verrou: l = _vh.setdefault(h, threading.Lock())
    with l:
        a, pause = time.time() - _der.get(h, 0), allure(url)
        if a < pause: time.sleep(pause - a)
        try: r = _brut(url)
        except urllib.error.HTTPError as e: r = (e.code, url, "")
        except Exception: r = (0, url, "")
        _der[h] = time.time()
    if r[0] == 200 and (re.search(r"/(__bot|js-challenge|cdn-cgi)/", r[1]) or (len(r[2]) < 6000 and re.search(r"(?i)captcha|challenge|enable javascript and cookies", r[2]))):
        return -2, r[1], ""                       # un défi anti-robot est un refus : on s'arrête là
    return r


def rendu(url):
    """La même page, ouverte par un navigateur : certains sites ne la remplissent qu'à l'affichage."""
    if not permis(url): return -1, url, ""
    try:
        r = subprocess.run(["node", os.path.join(ICI, "rendu.js"), url], capture_output=True, text=True, timeout=120)
        j = json.loads(r.stdout)
        return j["code"], j["url"], j["html"]
    except Exception as e: return 0, url, ""


# ------------------------------------------------------------------ lecture d'une page
BLOCS = set("address article aside blockquote br button dd details div dl dt figcaption figure footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol option p section summary table tbody td tfoot th thead time tr ul a span strong em b i label".split())
JETER = "script style noscript svg template iframe nav form select option button".split()
AUTRES = re.compile(r"^(similar (?:events?|artists?|shows?)|gelijkaardige|save the date|vous pourriez|à (voir|découvrir|lire) aussi|vous aimerez|voir aussi|autres? (spectacle|évén|even|concert|activit|film|date)|related|you (may|might) also|ook interessant|(les )?prochains (évén|spectacle|concert)|(les )?concerts à venir|other (upcoming|events|shows)|upcoming|discover (also|more)|suggestions|dans le même|aussi à l'affiche|également|more events|meer |plus d'évén|articles? (liés|similaires)|événements? (similaires|liés)|show all|toute la programmation|next events?|à venir\b|recently|newsletter|abonnez|suivez[- ]nous|restez informé|inscrivez)", re.I)


def arbre(h):
    h = re.sub(r"^\s*<\?xml[^>]*\?>", "", h)
    try: d = lxml.html.fromstring(h)
    except Exception: return None
    for e in list(d.iter()):
        if not isinstance(e.tag, str):            # commentaires, instructions
            _ote(e)
    return d


def socle(d, u):
    """<base href> : le point d'où partent les liens relatifs d'une page. L'ignorer fabrique des adresses qui n'existent pas."""
    b = d.find(".//base")
    return urllib.parse.urljoin(u, b.get("href") or "") if b is not None else u


def _ote(e):
    p = e.getparent()
    if p is None: return
    if e.tail:
        q = e.getprevious()
        if q is not None: q.tail = (q.tail or "") + " " + e.tail
        else: p.text = (p.text or "") + " " + e.tail
    p.remove(e)


def texte(e):
    """Le texte d'un élément, une ligne par bloc : deux blocs voisins ne se collent jamais."""
    out = []
    def va(n):
        if not isinstance(n.tag, str):
            if n.tail: out.append(n.tail)
            return
        b = n.tag in BLOCS
        if b: out.append("\n")
        if n.tag == "time" and n.get("datetime") and re.match(r"20\d\d-\d\d-\d\d", n.get("datetime")) and not re.search(r"\d", n.text_content() or ""): out.append(n.get("datetime"))
        if n.text: out.append(re.sub(r"\s+", " ", n.text))
        for c in n: va(c)
        if b: out.append("\n")
        if n.tail: out.append(re.sub(r"\s+", " ", n.tail))
    t0 = e.tail; e.tail = None
    try: va(e)
    finally: e.tail = t0
    t = _html.unescape("".join(out)).replace("\xa0", " ").replace("\u202f", " ").replace("\u200b", "")
    return "\n".join(x for x in (re.sub(r"\s+", " ", l).strip() for l in t.split("\n")) if x)


def metas(d):
    m = {}
    for e in d.iter("meta"):
        k = (e.get("property") or e.get("name") or "").lower()
        if k and e.get("content"): m.setdefault(k, re.sub(r"\s+", " ", _html.unescape(e.get("content"))).strip())
    t = d.find(".//title"); m["title"] = re.sub(r"\s+", " ", t.text_content()).strip() if t is not None else ""
    return m


def ld(d):
    out = []
    def plat(o):
        if isinstance(o, list):
            for x in o: plat(x)
        elif isinstance(o, dict):
            if "@graph" in o: plat(o["@graph"])
            out.append(o)
            if isinstance(o.get("subEvent"), (list, dict)): plat(o["subEvent"])
    for s in d.iter("script"):
        if "ld+json" not in (s.get("type") or ""): continue
        b = s.text_content()
        for x in (b, _html.unescape(b), re.sub(r"[\x00-\x1f]+", " ", b)):
            try: plat(json.loads(x.strip().rstrip(";"))); break
            except Exception: pass
    return [o for o in out if "Event" in str(o.get("@type", "")) or "Festival" in str(o.get("@type", ""))]


GENRES = [
    ("Expo", r"expo(sition)?s?|exhibitions?|tentoonstelling(en)?"), ("Opéra", r"op[ée]ras?|art lyrique|lyrique"),
    ("Danse", r"danse|dance|dans|bal|ballet|chor[ée]graphi\w*|hip[- ]hop dance"), ("Humour", r"humour|humoriste|stand[- ]?up|comedy|seul(e)?[- ]en[- ]sc[èe]ne|one[- ](?:wo)?man[- ]show|impro(visation)?|caf[ée][- ]th[ée][âa]tre"),
    ("Famille", r"jeune public|jeunes publics|en famille|famille|kids|enfants?|family|familie(voorstelling)?|marionnettes?|contes?|b[ée]b[ée]s?|jeunesse"),
    ("Cirque", r"cirque|circus|magie"), ("Cinéma", r"cin[ée](ma|s|club)?|films?|projection|screening|documentaire"),
    ("Soirée", r"clubbing|club ?night|night(life)?|soir[ée]e|party|dj ?sets?|techno|house|f[êe]te"),
    ("Rencontre", r"rencontres?|conf[ée]rences?|d[ée]bats?|talks?|lectures?|lezing|table ronde|colloque|litt[ée]rature|po[ée]sie|podcast|causerie"),
    ("Visite", r"visites?( guid[ée]es?)?|guided tours?|rondleiding(en)?|balades?|walk"), ("Atelier", r"ateliers?|workshops?|stages?|cours|masterclass|initiation"),
    ("Festival", r"festivals?"),
    ("Concert", r"concerts?|musiques?|music|muziek|jazz|rock|pop|m[ée]tal|punk|hip[- ]?hop|rap|[ée]lectro(nique|nic)?|folk|soul|funk|blues|classique|classical|chanson|indie|reggae|world|r&b|r'n'b|live"),
    ("Théâtre", r"com[ée]die(?: musicale)?|vaudeville|trag[ée]die|th[ée][âa]tre|theatre|theater|pi[èe]ce|toneel|performance|spectacles?|arts de la sc[èe]ne"),
]
GENRES = [(n, re.compile(r"^(?:%s)(?:[ /,&•|·+-]+(?:%s|.{0,18}))?$" % (r, r), re.I)) for n, r in GENRES]


def genre(lignes, defaut):
    """Une étiquette de genre tient seule sur sa ligne ; un mot dans une phrase ne compte pas."""
    for l in lignes:
        loin = 0
        if isinstance(l, tuple): loin, l = l       # (distance au titre, ligne)
        if len(l) > 44: continue
        l = l.strip(" -–—•·|/#.").strip()
        if re.match(r"(?i)dans\s+[a-zà-ÿ]", l): continue       # « Dans la salle » : du français, pas de la danse en néerlandais
        if re.match(r"(?i)(chor[ée]graph\w*|musiques?|music|muziek)\b.*(interpr|compos|combat|origin|arrang|cr[ée]ation|sc[ée]no|costum|lumi|mise en|concept|texte|:)", l): continue      # un générique
        for n, rx in GENRES:
            if rx.match(l):
                if loin > 4 and n in ("Rencontre", "Atelier", "Soirée", "Visite") and defaut in ("Théâtre", "Danse", "Opéra", "Famille", "Humour"): continue      # « Rencontre » après le spectacle
                if n == "Danse" and defaut in ("Concert", "Soirée") and re.match(r"(?i)dance|bal\b", l): return defaut   # « dance » chez un disquaire n'est pas un ballet
                if n == "Théâtre" and defaut in ("Famille", "Danse", "Humour") and re.match(r"(?i)spectacles?|performances?", l): continue
                return n
    return defaut


def genre_titre(t, g, conf):
    """Ce que le titre dit sans détour l'emporte sur le genre habituel de la maison : « Atelier du thé » au théâtre n'est pas une pièce, « Midis du cinéma » au musée n'est pas une exposition."""
    p = sans_accent(t).strip(" «»'‘’\"–-:·")
    if re.match(r"feux? d'artifice", p): return "Festival"
    if re.match(r"(?:free guides?|gidsbeurt\w*|explore the|op ontdekking)\b", p): return "Visite"
    age = re.search(r"(?:\(|\[|\b)(\d{1,2})(?:,5)?\s?\+(?:\)|\]|$)", t); petit = bool(age and int(age.group(1)) <= 10)
    if re.match(r"(?:mini ?-?)?(?:stage|ateliers?|workshops?|masterclass\w*|cours|open class\w*|initiation|seances? de croquis|cafes? numeriques?|mercredis? numeriques?|auditions?|tissages?)\b", p) and not re.match(r"ateliers? de la\b|cours (?:toujours|d'eau|apres)|open class\w* (?:war|hero)", p): return "Atelier"
    if re.search(r"[–:-] (?:(?:deux|trois|un|mini)[- ])?ateliers?\b", p) and g not in ("Famille", "Expo"): return "Atelier"
    if re.match(r"(?:visites?|rondleiding\w*|guided tour|free guided|promenades?|balade|wandeling|stadswandeling|parcours guide|walk (?:&|and|et) talk|highlights tour|discovery tour|broodje brussel)\b", p) and not re.match(r"promenades? (?:musical|litteraire)|visite de la vieille", p) and not (p.startswith("broodje") and conf["cat"] == "Concert") or re.search(r"[–-] visite adaptee$", p): return "Visite"
    if re.match(r"(?:midis? du cinema|cine[- ]?club|expat cinema|projection|film screening|vr film)\b", p): return "Cinéma"
    if re.search(r"\bdj[- ]?set\b|@ la java\b|\bclubbing\b|\bparty\b(?! (?:game|de lancement))|^booma club", p) and g in ("Rencontre", "Concert") and not re.search(r"release party|birthday party", p): return "Soirée"
    if re.search(r"\bprojection (?:en presence|suivie|du film)", p) and g in ("Rencontre", "Concert", "Théâtre"): return "Cinéma"
    if re.search(r"\bstand[- ]?up\b", p) and g in ("Soirée", "Rencontre", "Concert", "Théâtre"): return "Humour"
    if re.match(r"(?:cine[- ]?concert)\b", p) and g not in ("Concert", "Famille"): return "Cinéma"
    if re.match(r"(?:conference|lezing|lecture (?:de|par|by)|meet the|rencontre|talk\b(?! show)|table ronde|debat|colloque|degustation|passa porta(?! festival))\b", p) and g not in ("Famille",): return "Rencontre"
    if re.match(r"(?:expo(?:sition)?s?\b(?!\w)|exhibition|tentoonstelling|vernissage|finissage)", p) and g not in ("Concert",): return "Expo"
    if (petit or re.match(r"(?:l'heure du conte|kids|tout[- ]petits|babel?kids|happy sunday|bozar sunday|kinderfuif|peuterplezier|voorlees\w*|startbabbels|babbeltuin|babysessies?)|.*\b(?:pour enfants|for kids|kids & family|family night|voor kinderen|en famille)\b", p) or re.search(r"\bKIDS\b", t)) and g in ("Concert", "Théâtre", "Danse", "Cinéma", "Expo", "Opéra", "Humour", "Cirque", "Festival", "Famille", "Rencontre"): return "Famille"
    if g == "Festival" and conf["cat"] in ("Famille", "Théâtre", "Danse", "Humour", "Concert") and not re.search(r"festival|noel au theatre|winter|summer|days?\b|weekend|week-end|nuit|fest\b|focus|city|cities", p): return conf["cat"]
    return g


AGE = [re.compile(x, re.I) for x in (
    r"^\W*(?:(?:spectacle|public|[âa]ge|jeune public|tout public|pour tous|familles?|enfants?)\s*[:•·|(–-]*\s*)?(?:d[èe]s|[àa] partir de|[àa]pd|vanaf|from|ages?)\s+(?:l'[âa]ge de\s+)?(\d{1,2})(?:[.,]5|\s?½)?\s*\+?\s*(?:ans|jaar|years?|j\b)",
    r"^\W*(\d{1,2})(?:[.,]5|\s?½)?\s?\+\s*(?:ans|jaar)?\W*$", r"^\W*(?:de\s+)?(\d{1,2})(?:[.,]5)?\s*(?:-|–|—|>|à|tot)\s*(\d{1,2})\s*(?:ans|jaar)\b", r"[(\[](\d{1,2})(?:[.,]5)?\s?\+(?:\s*ans)?[)\]]")]


def age(titre, lignes, general=False):
    """L'âge minimal, quand la page l'affiche à part (« Dès 3 ans », « 8+ », « 6 > 12 ans ») ou dans le titre (« Näcken (8+) »)."""
    m = AGE[3].search(titre)
    if m: return int(m.group(1))
    for k, l in enumerate(lignes):
        if len(l) > 60: continue
        if not general and re.search(r"(?i)pour les b[ée]b[ée]s|^\W*(?:d[èe]s la naissance|vanaf (?:de )?geboorte)", l): return 0
        for n, r_ in enumerate(AGE[:1] if general else AGE[:3]):
            m = r_.match(l)
            if m and int(m.group(1)) <= 18 and not (n == 2 and k > 20) and not re.search(r"€|gratuit|gratis|\d\s?eur", l, re.I): return int(m.group(1))      # « 6-9 ans » tout en bas : la garderie pendant la pièce
    return None


PRIX = re.compile(r"(?:€|eur(?:os?)?)\s?(\d{1,3}(?:[.,]\d{1,2})?)|(\d{1,3}(?:[.,]\d{1,2})?)\s?(?:€|eur(?:os?)?\b)", re.I)
LIBRE = re.compile(r"^(?:(?:prix|tarif|price|entr[ée]e|acc[èe]s|entrance|entry|toegang|inkom|ticket|participation)s?\s*[:\-–]?\s*)?(?:gratuit(?:e|s)?|libre|free|gratis|entr[ée]e (?:libre|gratuite)|acc[èe]s libre|free (?:entrance|entry|admission)|(?:entrance|entry|admission) free|gratis toegang|100 ?% gratuit)(?:\s*(?:sur r[ée]servation|et ouvert à tou\w+|entrance|entry))?[.!]?$", re.I)


FRAIS = re.compile(r"(?i)\b(frais|fees?|kosten|service|vestiaire|parking|boisson|drink|catalogue|consommation|livre|don|article 27|membre|member|subside|abonnement|pass\b|budget|cocktail)")


def prix(lignes):
    """0 si l'entrée est annoncée libre, sinon le plus petit tarif — hors tickets Article 27 (1,25 €)."""
    v = []
    for i, l in enumerate(lignes):
        if LIBRE.match(l.strip()): return 0
        if FRAIS.search((lignes[i - 1] if i and len(l) < 14 else "") + " " + l): continue
        for a, b in PRIX.findall(l):
            x = float((a or b).replace(",", "."))
            if 2 <= x <= 250: v.append(x)
    if not v: return None
    m = min(v)
    if m > 120: return None
    return int(m) if m == int(m) else m


PETITS = set("de des du d la le les l et ou à a au aux en un une sur dans par pour avec van het een en of the and of in on at to for der die das von".split())


def casse(t):
    """« LA CONFUSION DES SENTIMENTS » crie : on rend « La Confusion des Sentiments »."""
    # une suite de mots en capitales au milieu d'un titre se traite comme un titre entier
    m = re.match(r"^((?:[^\W\d_a-zà-ÿ]{2,}[\s'’:,!?.&-]*){3,})(.*[a-zà-ÿ].*)$", t)
    if m and len(m.group(1)) > 12: return casse(m.group(1).rstrip()) + " " + m.group(2).lstrip()
    lettres = [c for c in t if c.isalpha()]
    if len(lettres) < 5 or sum(c.isupper() for c in lettres) < 0.85 * len(lettres) or re.search(r"\d", t) and len(lettres) < 9: return t
    out, debut = [], True
    for m in re.finditer(r"[^\W\d_]+|[\W\d_]+", t):
        w = m.group(0)
        if not w[0].isalpha(): out.append(w); debut = debut or bool(re.search(r"[:.!?(«/&+|–—]\s*$", w)); continue
        l = w.lower()
        out.append(l if l in PETITS and not debut else w if len(w) <= 3 and l not in PETITS and not re.search(r"[aeiouyàâéèêëîïôûù]", l) else l[0].upper() + l[1:]); debut = False
    return "".join(out)


DATE_TITRE = re.compile(r"(?i)\s+(\d{1,2})\s+(jan|f[ée]v|mar|avr|mai|jui|juil|ao[ûu]|sep|oct|nov|d[ée]c)[a-zéû]*\.?\s+(20\d\d)\s+(\d{1,2}):(\d\d)$")
MOIS3 = {m: i + 1 for i, m in enumerate("jan fev mar avr mai jui juil aou sep oct nov dec".split())}


def propre(t):
    """Ce que les sites collent autour du titre : « Activité « … » », « en concert à Bruxelles », une date."""
    t = re.sub(r"\s+", " ", _html.unescape(t)).strip()
    t = re.sub(r"^(?:Activité|Événement|Concert|Spectacle)\s*«\s*(.+?)\s*»$", r"\1", t)
    t = re.sub(r"\s*(?:[–—-]\s*)?\(?\d{4}-\d\d-\d\d \d\d:\d\d\)?$", "", t)
    t = re.sub(r"\s*(?:\(?en concert\)? )?(?:à|@|in) (?:Bruxelles|Brussels?)$", "", t, flags=re.I)
    t = re.sub(r"^\*?en scolaire\*?\s*", "", t, flags=re.I)
    t = re.sub(r"\s*\(\d{1,2}(?:er)?\s+(?:janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre)(?:\s+20\d\d)?\)", "", t, flags=re.I)      # « Ciné-concert (27 décembre 2026) - … »
    t = re.sub(r"^shows?\s*:\s*", "", t, flags=re.I)
    t = re.sub(r"^(?:new date|nouvelle date|nieuwe datum|fuse presents|concert)\s*(?::|\s-\s)\s*(?=\S)", "", t, flags=re.I)      # « New date: Hatik », « Concert - Ignez » : le reste de la fiche le dit déjà
    t = re.sub(r"^st(?:\s|:)+(?:fr|nl|en)(?:\s?/\s?(?:fr|nl|en))*\s+(?=[A-Z])", "", t, flags=re.I)                             # « st FR/NL You Can See Everything »
    t = re.sub(r"(?<=\S)\s*(?:[–—·|-]\s*)?\b[0-3]?\d[./][01]?\d[./](?:20)?\d\d$", "", t)                                    # « Damien Gillard 11.02.2027 »
    t = re.sub(r"\s*\((?:janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre)\)$", "", t, flags=re.I)      # « La soirée Stand-Up du Kings (janvier) » : une seule soirée, tous les mois
    t = re.sub(r"^expositions?\s+[«\"“]\s*(.+?)\s*[»\"”]$", r"\1", t, flags=re.I)
    t = re.sub(r"(?<=\s)'\s*([^']+?)\s*'$", r"'\1'", t)                                                                       # « Sophie Nys - 'Lying in Repose ' »
    t = re.sub(r"(?<=\S)\s+[–—·|-]\s+[0-3]\d[./][01]\d$", "", t)                                                              # « … - 01.04 »
    return casse(t.strip(" -–—|·•★*").strip())


REBUT = re.compile(r"(?i)^(spectacles? pass[ée]s?|saison( \d.*)?|programm\w+(?: \d[\d -]*)?|archives?|agenda|nightlife|calendrier|[ée]dito|newsletter|.*our new agenda is out.*|upcoming exhibitions.*|projets? .*(publique|peca|instruction).*|autres projets|accueil|home|expositions?|[ée]v[ée]nements?|la culture a de la classe|bon cadeau|carte cadeau|cadeau.*|abonnements?.*|location.*|offrez.*|tickets?|r[ée]server|test.*|page.*introuvable|404.*|distribution: .*|.* old|.*\(copie\))$")
COMPLET = re.compile(r"^(complet|sold ?out|uitverkocht|volzet|[ée]puis[ée])\b", re.I)
FERME = re.compile(r"^(exceptionally closed|closed\b|ferm[ée]\b|fermeture|gesloten|no concert|rel[âa]che\b|private event|soir[ée]e priv[ée]e|[ée]v[ée]nement priv[ée])", re.I)
ANNULE = re.compile(r"^(annul[ée]e?s?|cancell?ed|geannuleerd|afgelast|report[ée]e?s?|postponed|uitgesteld)\b", re.I)
MOT_X, MOT_A = r"(?:complet|sold[ -]?out|uitverkocht|volzet|wachtlijst|liste d.attente|waiting ?list)", r"(?:annul[ée]e?s?|cancell?ed|geannuleerd|afgelast|report[ée]e?s?|postponed|uitgesteld)"
ETAT_AVANT, ETAT_APRES = [re.compile(x, re.I) for x in (r"^\W*(?:(%s)|(%s))\s*[|:!)\]–—-]+\s*(?=\S)" % (MOT_X, MOT_A), r"\s*[|:(\[–—-]+\s*(?:(%s)|(%s))\W*$" % (MOT_X, MOT_A))]


def etat_titre(t):
    """« VOLZET | De Leeslampjes », « MorMor | cancelled » : le titre sans l'étiquette, et l'état (« x » complet, « a » annulé)."""
    e = ""
    for r in (ETAT_AVANT, ETAT_APRES):
        m = r.search(t)
        if m and len(t) - (m.end() - m.start()) >= 2: e = "a" if m.group(2) or e == "a" else "x"; t = (t[:m.start()] + t[m.end():]).strip()
    return t, e


MOTS_DATE = re.compile(r"(?i)\b(?:janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre|january|february|march|april|june|july|august|september|october|november|december|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|\w+day|jusqu\w*|until)\b")


def ailleurs(t, conf):
    """La salle nommée à côté de la date quand ce n'est pas celle qui programme : [lat, lon, nom], ou False hors Région."""
    for nom, rx, la, lo in SALLES:
        if nom == conf["nom"]: continue
        if rx.search(t): return False if la is None else [la, lo, nom]
    return None


CATS = {}


def court(n):
    """« Contretype, Centre d'art photo / photo art center » -> « Contretype » : le nom sous lequel on connaît le lieu."""
    n = re.sub(r"\s+", " ", n).strip(); al = next((x[0] for x in SALLES if x[2] is not None and x[1].search(n)), None)
    if al: return al
    n = re.sub(r"^(?:Le |La |Les |L['’])(?=Mus[ée]e|Fondation|Maison)", "", n); t = re.split(r" [-–—] |, | / | \(", n)[0].strip()
    return t if len(t) >= 5 else n


def lit_fiche(url, h, conf, auj):
    """Tout ce qu'une fiche dit, sans rien décider de ce qui est commun à tout le site."""
    d = arbre(h)
    if d is None: return None
    m = metas(d); L = ld(d); r = {"u": url, "og": m.get("og:title", ""), "ti": m["title"], "ld": []}
    for o in L[:60]:
        n = o.get("name"); n = n.get("@value") if isinstance(n, dict) else n[0] if isinstance(n, list) and n else n
        if not n or not o.get("startDate"): continue
        of = o.get("offers"); of = of[0] if isinstance(of, list) and of else of
        px = of.get("price") or of.get("lowPrice") if isinstance(of, dict) else None
        lo = o.get("location"); lo = lo[0] if isinstance(lo, list) and lo else lo; ad = lo.get("address") if isinstance(lo, dict) else ""
        ad = " ".join(str(ad.get(k) or "") for k in ("streetAddress", "postalCode", "addressLocality")) if isinstance(ad, dict) else str(ad or "")
        r["ld"].append([_html.unescape(str(n)).strip(), str(o["startDate"]), str(o.get("endDate") or ""), str(px) if px not in (None, "") else "", re.sub(r"\s+", " ", _html.unescape(str(lo.get("name") or "") + " | " + ad)).strip()[:160] if isinstance(lo, dict) else ""])
    for t in JETER:
        for e in list(d.iter(t)):
            if t == "script" and "ld+json" in (e.get("type") or ""): continue
            _ote(e)
    for e in list(d.iter("script")): _ote(e)
    corps = d.find(".//body"); corps = corps if corps is not None else d
    if conf.get("sans_ld"): r["ld"] = []          # la page décrit d'autres événements que le sien
    h1 = [re.sub(r"\s+", " ", x.text_content()).strip() for x in corps.iter(conf["titre"] if conf.get("titre") in ("h2", "h3") else "h1")]; r["h1"] = [x for x in h1 if x][:3]
    for t in ("header", "footer"):
        for e in list(corps.iter(t)):
            if t == "header" and e.find(".//h1") is not None: continue
            _ote(e)
    # une vignette vers une AUTRE fiche porte une autre date : elle part, avec sa carte
    motif = re.compile(conf["motif"] + r"/?$"); moi = chemin(url); pied = socle(d, url)
    for a in list(corps.iter("a")):
        c = chemin(urllib.parse.urljoin(pied, a.get("href") or ""))
        if a.getparent() is None or not motif.match(c) or c.rstrip("/") == moi.rstrip("/"): continue
        e = a
        while e.getparent() is not None and e.getparent() is not corps:
            p = e.getparent()
            if p.find(".//h1") is not None or len(p.text_content()) > 500: break
            e = p
        if e.find(".//h1") is None: _ote(e)
    r["tx"] = texte(corps)[:12000]
    return r


def chemin(u):
    return urllib.parse.unquote(urllib.parse.urlparse(u).path or "/")


def commun(textes, seuil):
    """Les lignes longues présentes sur beaucoup de fiches du même site : le gabarit, pas le contenu."""
    c = collections.Counter()
    for t in textes:
        for l in set(t.split("\n")):
            if len(l) > 3: c[l] += 1
    return {l for l, n in c.items() if n >= seuil}


def segments(titres):
    """« Villa - Théâtre des Martyrs » : le morceau qui revient partout est le nom du site."""
    c = collections.Counter()
    for t in titres:
        for s in set(re.split(r"\s+[-–—|•/·]\s+|\s*[|•]\s*", t)): c[s.strip().lower()] += 1
    n = max(1, len([t for t in titres if t]))
    return {s for s, k in c.items() if s and k >= 3 and k >= 0.4 * n}


def nettoie(t, seg):
    p = [x for x in re.split(r"(\s+[-–—|•/·]\s+|\s*[|•]\s*)", t)]
    out = ""
    for i in range(0, len(p), 2):
        if p[i].strip().lower() in seg: continue
        out += (p[i - 1] if i and out else "") + p[i]
    return out.strip(" -–—|•/·")


DATE_SEULE = re.compile(r"^[\d\s./:h-]+$")


def titre(f, segO, segT, freq, conf):
    """og:title, h1 et <title> se recoupent ; on garde ce qui n'est ni le nom du site ni une date."""
    og, ti = nettoie(f["og"], segO), nettoie(f["ti"], segT)
    ok = lambda x: x and len(x) > 1 and not DATE_SEULE.match(x) and freq.get(x.lower(), 0) < 3
    hs = [x for x in f["h1"] if ok(x)]
    n0 = nettoie(f["ld"][0][0], segO | segT) if f["ld"] else ""
    if ok(n0): return n0
    for h in hs:
        for x in (og, ti):
            if not ok(x): continue
            a, b = sans_accent(h), sans_accent(x)
            if a == b: return h
            if a.startswith(b): return x
            if b.startswith(a): return h if len(h) > 3 else x
    pref = conf.get("titre")
    if pref in ("h1", "h2", "h3") and hs: return hs[0]
    for x in ((og, ti) if hs or og or ti else ()):
        if ok(x): return x
    return hs[0] if hs else ""


TARIF_DIT = re.compile(r"(?i)^\W*(?:(?:prix|tarif)s?|standard|plein|normal|adultes?|entr[ée]es?|tickets?|billets?|inkom|prijs|price|en ligne|sur place|pr[ée]vente|presale|door|buy tickets|tout public|tous publics|young|[ée]tudiant|senior|gratuit|[-<] ?\d\d\b)")


RUBRIQUE = re.compile(r"(?i)^\W*(?:prix|tarifs?|tarieven|prijs\??|prices?|pricing|entr[ée]es?|inkom)\W*$")


def montants_dits(L, gab):
    """Sans les montants pris dans une phrase que chaque page répète ; avec ceux qu'une étiquette ou un titre « Tarif » présente, même si toutes les pages de la maison portent les mêmes."""
    return [l for k, l in enumerate(L) if l not in gab or not tarifs.SUITE.search(l) or re.match(r"^[\d\s:.hu€,*/|>›–—-]+$", l) or len(l) < 80 and TARIF_DIT.match(l) or k and RUBRIQUE.match(L[k - 1]) and len(l) < 160]


GENERIQUE = re.compile(r"(?i)^(?:conf[ée]rences?|ateliers?|rencontres?|visites?(?: guid[ée]es?)?|lectures?|workshops?|projections?|lezing|rondleiding|guided tours?|talks?)$")


def precise(ti, L):
    """« Conférence », tout court : la ligne d'après dit laquelle ; à défaut, l'exposition dont elle parle."""
    for i in reversed([i for i, l in enumerate(L) if sans_accent(l).strip() == sans_accent(ti)]):
        s = L[i + 1].strip() if i + 1 < len(L) else ""
        if not 8 <= len(s) <= 110 or len(s.split()) < 3 or s.endswith(".") or re.search(r"[{};]", s) or re.search(r"\d{1,2}[:h/.]\d\d|\b20\d\d\b|€", s): continue
        return ti + " " + s if re.match(r"(?:avec|autour|par|sur|de|du|des|met|over|with|by|on|about)\b", s) else s
    m = re.search(r"l[’']exposition\s+([A-ZÉÈ][^.,;()\n]{2,48}?)(?=\s+(?:qui|que|dans|à|au|aux|sera|est|explore|organis)|[.,;()\n])", "\n".join(L))
    return "%s : %s" % (ti, m.group(1)) if m else ti


def jour_mois(jo, mo, auj):
    """Une date écrite sans année, « 26/12 » : la plus plausible autour d'aujourd'hui (dates.annee), ou None.
    Avant, on prenait l'année en cours, puis la suivante si le jour était passé de plus de soixante jours. Le 1er janvier 2027, les cinquante-neuf séances
    de Noël au théâtre, finies la veille, sont ainsi reparties pour décembre 2027."""
    try: return annee(None, int(mo), int(jo), auj)
    except (TypeError, ValueError): return None


def moma(tx, auj):
    """La Montagne magique : (titre, séances tout public). Les heures des écoles sont à côté, sous leur propre intertitre."""
    L = tx.split("\n"); S_, pub = [], True
    for i, l in enumerate(L):
        if re.match(r"(?i)\W*scolaires?\W*$", l): pub = False
        elif re.match(r"(?i)\W*tout public\W*$", l): pub = True
        m = re.match(r"\s*(\d{1,2})/(\d{1,2})\s*:?\s*(.*)$", l)
        if not m or not pub: continue
        suite = m.group(3) if re.search(r"\d", m.group(3)) else L[i + 1] if i + 1 < len(L) else ""
        j = jour_mois(m.group(1), m.group(2), auj)
        if j is None: continue
        for h in re.finditer(r"(?<!\d)([01]?\d|2[0-3])\s?h\s?([0-5]\d)?", suite): S_.append((j, int(h.group(1)) * 60 + int(h.group(2) or 0)))
    if not S_:                                       # une rencontre : « Jeu. 4 fév. », « 20h30—21h30 »
        s, _ = seances("\n".join(L[:16]), auj); S_ = [(a, b) for a, b, *_ in s if b is not None]
    return L[0].strip() if L else "", list(dict.fromkeys(S_))


CONGES = [(dt.date(2026, 12, 21), dt.date(2027, 1, 3)), (dt.date(2027, 2, 8), dt.date(2027, 2, 14)), (dt.date(2027, 2, 22), dt.date(2027, 3, 7)), (dt.date(2027, 3, 29), dt.date(2027, 4, 11)), (dt.date(2027, 4, 26), dt.date(2027, 5, 9)), (dt.date(2027, 7, 1), dt.date(2027, 8, 31))]


def scolaire(j, mn):
    if mn is None or j.weekday() > 4 or any(a <= j <= b for a, b in CONGES): return False
    return mn < 13 * 60 if j.weekday() == 2 else mn < 15 * 60 + 30


def liste(conf, auj, note):
    """Les liens des fiches, dans l'ordre des pages de liste, avec le texte de leur carte."""
    rx = re.compile(conf["motif"] + r"/?$"); liens = collections.OrderedDict(); cartes = {}; adresses = []; lues = set(); haut = auj + dt.timedelta(days=HORIZON)
    for g in conf["listes"]:                       # « /agenda/%Y/%m » : ce mois-ci et les suivants
        if "%m" in g:
            for k in range(conf.get("mois", 1) + 1):
                a_, m_ = divmod(auj.month - 1 + k, 12); adresses.append(g.replace("%Y", str(auj.year + a_)).replace("%m", "%02d" % (m_ + 1)))
        else: adresses.append(g)
    for g in adresses:
        vides, p0, compte = 0, conf.get("p0", 1), "%d" in g; u = g.replace("%d", str(p0))
        for p in range(p0, p0 + (conf.get("pages", 1) if compte else 1 + conf.get("suite", 0 if "%m" in "".join(conf["listes"]) else 10))):
            if compte: u = g.replace("%d", str(p))
            c, vrai, h = (rendu if conf.get("rendu") else lire)(u)
            if c != 200:
                if compte or p == p0 or c != -1: note.append("%s -> %s" % (u, {-1: "robots.txt l'interdit", -2: "défi anti-robot", 0: "injoignable"}.get(c, c)))
                else: note.append("la suite de la liste est interdite aux robots")
                break
            d = arbre(h); neuf = []; lues |= {u, vrai}
            if d is None: break
            hote = urllib.parse.urlparse(vrai).netloc.replace("www.", ""); pied = socle(d, vrai)
            if conf.get("json_liens"):              # la page porte la liste complète dans son champ de recherche
                for y in dict.fromkeys(x.replace("\\/", "/") for x in re.findall(conf["json_liens"], h)):
                    if y not in liens: liens[y] = 1; cartes.setdefault(y, ""); neuf.append(y)
            for a in d.iter("a"):
                try: y = urllib.parse.urljoin(pied, (a.get("href") or "").strip())
                except ValueError: continue
                q = urllib.parse.urlparse(y)
                if q.netloc.replace("www.", "") != hote or not rx.match(urllib.parse.unquote(q.path)) or (conf.get("sauf") and re.search(conf["sauf"], q.path)): continue
                y = ascii_(q._replace(fragment="", query=q.query if conf.get("requete") else "").geturl())
                e, t = a, ""
                for _ in range(6):                  # la carte autour du lien : son texte sert de recours
                    t = texte(e)
                    if len(t) > 50 or e.getparent() is None: break
                    if len(e.getparent().text_content()) > 420: break
                    e = e.getparent()
                cartes.setdefault(y, "")
                if len(t) > len(cartes[y]) and len(t) < 700: cartes[y] = t
                if y not in liens: liens[y] = 1; neuf.append(y)
            vides = 0 if neuf else vides + 1
            if vides >= 2: break
            if not compte:                          # la page suivante est celle que la page donne ; on s'arrête quand elle ne montre plus que du passé ou du trop lointain
                if conf.get("json_liens"): break
                jours = [[x[0] for x in s] + [x[1] for x in q] for s, q in (seances(cartes[y], auj, False) for y in neuf) if s or q]
                if p > p0 and len(jours) >= 3 and all(max(x) < auj or min(x) > haut for x in jours): break
                u = suite.suivante(d, vrai, lues)
                if not u: break
    return liens, cartes


def commune(fiches, conf, auj, note, t0, cartes={}):
    """L'agenda d'une commune : chaque fiche dit la salle, l'adresse, les séances ou les heures d'ouverture."""
    haut, out, perdus = auj + dt.timedelta(days=HORIZON), [], []
    for f in fiches:
        x = communes.LECTEURS[conf["commune"]](f["tx"], cartes.get(f["u"], ""), auj); m_ = re.search(r"\n([^\n]+)\nCatégorie :\n", f["tx"]); f["frais"] = 5
        if not x: continue
        ti = propre(x.get("titre") or (m_.group(1) if m_ else (f["h1"] or [f["ti"]])[0]))
        if not ti or FERME.match(ti) or REBUT.match(ti) or communes.REBUT.search(ti): continue
        S = sorted({(j, mn, fi) for j, mn, fi in x["S"] if auj <= j <= haut}, key=lambda s: (s[0], s[1] or 0)); P = x["P"] if x["P"] and x["P"][1] >= auj and x["P"][0] <= haut else None
        if not S and not P: continue
        long_ = (x["P"][1] - x["P"][0]).days if x["P"] else 0
        if len(S) >= 8 and x["cat"] in (None, "Atelier", "Rencontre", "Famille", "Soirée") and conf["commune"] != "ixelles": continue      # chaque mercredi à quinze heures : un cours, pas une sortie
        if not S and (x["cat"] == "Atelier" or x["cat"] is None and re.search(r"(?i)inschrijv|inscri(?:re|ption)", x["texte"])) and long_ > 30: continue      # un cours de l'année n'est pas une sortie
        q = next((y for n in [x["salle"]] + re.split(r"\s+[-–|]\s+", x["salle"]) for y in [ou.salle_de(n)] if y), None)
        if q: sa, la, lo = (x["salle"] if q[0] == conf["nom"] else q[0]), q[1], q[2]
        else:
            g = situe(x["rue"], x["num"] or "1", x["cp"])
            if not g: perdus.append("%s (%s)" % (x["salle"], x["rue"])); continue
            sa, la, lo = court(x["salle"]), g[0], g[1]
        ad = "%s%s, %s" % (x["rue"], " " + x["num"] if x["num"] else "", x["cp"])
        c = x["cat"] or ("Théâtre" if "sc" in x["brut"] else "Festival" if re.search(r"(?i)march[ée] de no[ëe]l|brocante|braderie", ti + x["texte"][:400]) else "Rencontre")
        if x["cat"] is None and "sc" in x["brut"]: c = "Cirque" if re.search(r"(?i)\bcirque\b", ti + " " + x["salle"]) else CATS.get(sa) if CATS.get(sa) not in (None, "Concert", "Expo", "Rencontre") else "Théâtre"
        c = genre_titre(ti, c, dict(conf, cat=c)); base = {"n": ti[:150], "u": f["u"], "c": c, "l": [la, lo, None], "_s": sa, "_a": ad}
        T_ = [l for l in x["texte"].split("\n") if l.strip()]
        if x["prix"] is not None: base["p"] = x["prix"]
        a_ = age(ti, T_)
        if a_ is not None: base["g"] = a_
        if c == "Concert":
            s_ = styles.lit([], ti, sa) or presentation.style(" ".join(T_))
            if s_: base["t"] = " ".join(s_)
        for j, mn, fi in S[:60]:
            e = dict(base); e["d"] = j.isoformat() + "T" + ("%02d:%02d" % divmod(mn, 60) if mn is not None else "00:00")
            if mn is None: e["h"] = 0
            elif fi is not None: e["f"] = (j if fi > mn else j + dt.timedelta(days=1)).isoformat() + "T%02d:%02d" % (fi // 60 % 24, fi % 60)
            out.append(e)
        if not S and long_ <= 550:
            mn = bmusees.debut(x["oh"]) if x["oh"] else x.get("debut"); e = dict(base); e.update(k=1, d=P[0].isoformat() + "T" + ("%02d:%02d" % divmod(mn, 60) if mn is not None else "00:00"), f=P[1].isoformat() + "T23:59")
            if mn is None: e["h"] = 0
            if x["oh"]: e["oh"] = x["oh"]
            out.append(e)
        f["frais"] = 2 if S and S[0][0] <= auj + dt.timedelta(days=9) else 5
    if perdus: note.append("salles à situer : " + " ; ".join(sorted(set(perdus)))[:300])
    note.append("%d fiches, %d datées, %.0f s" % (len(fiches), len({e["u"] for e in out}), time.time() - t0)); return out, note


def base_famille(conf, ti):
    """Pour un spectacle d'enfants, le prix de l'enfant est un prix ordinaire."""
    return conf["cat"] == "Famille" or genre_titre(ti, conf["cat"], conf) == "Famille"


def recolte(conf, auj, cache, voir=False):
    """Une salle : ([événements], compte rendu)."""
    note, t0 = [], time.time()
    if conf.get("api"): return {"tribe": tribe, "jours": par_jour, "ical": ical, "hebdo": hebdo, "festival": festival, "cartes": programme_cartes}[conf["api"]](conf, auj, note)
    liens, cartes = liste(conf, auj, note)
    if not liens: note.append("aucun lien de fiche"); return [], note
    haut, bas = auj + dt.timedelta(days=HORIZON), auj; nuit = conf["cat"] == "Soirée"
    # une carte qui porte une date passée ou trop lointaine dispense de lire la fiche
    file_ = []
    for u in liens:
        s, p = seances(cartes[u], auj, nuit)
        ds = [x[0] for x in s] + [x[1] for x in p]; db = [x[0] for x in s] + [x[0] for x in p]
        if ds and (max(ds) < bas or min(db) > haut) and not conf.get("tout"): continue
        file_.append(u)
    lim = conf.get("max", 120); fiches = []
    if len(file_) > lim: note.append("%d fiches, %d lues" % (len(file_), lim))
    for u in file_[:lim]:
        k = cache.get(u)
        if k and k.get("v") == 3 and (auj - dt.date.fromisoformat(k["lu"])).days < k.get("frais", 1): fiches.append(k); continue
        c, vrai, h = (rendu if conf.get("rendu") == "tout" else lire)(u)
        if c != 200: continue
        f = lit_fiche(vrai, h, conf, auj)
        if f:
            f["u"] = u; f["lu"] = auj.isoformat(); f["v"] = 3; fiches.append(f); cache[u] = f
    if not fiches: note.append("aucune fiche lisible"); return [], note
    if conf.get("commune"): return commune(fiches, conf, auj, note, t0, cartes)
    gab = commun([f["tx"] for f in fiches], max(4, 0.5 * len(fiches))) if len(fiches) >= 6 else set()
    phrases = collections.Counter(l for f in fiches for l in set(f["tx"].split("\n")) if len(l) > 25 and re.search(r"\d", l) and len([w for w in re.findall(r"[A-Za-zÀ-ÿ]{3,}", l) if not MOTS_DATE.fullmatch(w)]) >= 4)
    gab |= {l for l, n in phrases.items() if n >= 4}
    segO, segT = segments([f["og"] for f in fiches]), segments([f["ti"] for f in fiches])
    for s in (segO, segT): s.add(conf["nom"].lower())          # « Opening Salon Claus – les ateliers claus » : le nom de la maison, même quand elle n'a qu'une fiche
    freq = collections.Counter(x.lower() for f in fiches for x in {nettoie(f["og"], segO), nettoie(f["ti"], segT), *f["h1"]} if x)
    # l'étiquette collée au titre (« Théâtre », juste au-dessus) dit le genre, même si beaucoup de pages la portent ; le menu, lui, est le même partout
    cote = collections.Counter()
    for f in fiches:
        T_ = f["tx"].split("\n"); t_ = sans_accent(titre(f, segO, segT, freq, conf))[:22]; k_ = next((i for i, l in enumerate(T_) if t_ and sans_accent(l).startswith(t_)), None)
        if k_ is not None: cote.update((d_, T_[k_ + d_].strip()) for d_ in (-2, -1, 1, 2) if 0 <= k_ + d_ < len(T_))
    out = []; ailleurs_ = []                       # les salles nommées qu'on ne sait pas situer : le compte rendu les donne
    for f in fiches:
        f["frais"] = 1
        ti = titre(f, segO, segT, freq, conf); carte = cartes.get(f["u"], ""); chez = None
        # « Du 20 octobre au 29 décembre 2024 » : une rétrospective d'il y a deux ans, restée en ligne, n'est pas pour l'automne prochain
        if conf.get("lecteur") != "bm" and not any(x[1][:10] >= bas.isoformat() for x in f["ld"] if x[1]) and not any(x >= bas for x in datees(carte)):
            T_ = f["tx"].split("\n"); k_ = next((i for i, l in enumerate(T_) if ti and sans_accent(l).startswith(sans_accent(ti)[:22])), 0)
            if archive(f["tx"], auj, "\n".join(T_[max(0, k_ - 10):k_ + 25])): f["frais"] = 5; continue
        if conf.get("titre_avant"):                # le Magasin 4 titre ses pages par le style ; les groupes sont les lignes suivies d'un pays
            T_ = f["tx"].split("\n"); g_ = list(dict.fromkeys(T_[i - 1] for i in range(1, len(T_)) if re.fullmatch(conf["titre_avant"], T_[i].strip()) and 1 < len(T_[i - 1]) < 60))
            if g_: ti = " + ".join(casse(x) for x in g_[:4])
        if conf.get("titre_lieu"):                 # « Mahler 9 · 04.02.2027 · Flagey »
            m = re.match(r"(.+?)\s+·\s+(?:.*\s·\s+)?\d\d\.\d\d\.\d{4}\s+·\s+(.+)$", f["og"])
            if not m: continue
            ti = m.group(1); s_ = ou.salle_de(m.group(2)) or ou.phrase("→ " + m.group(2))
            if not s_:
                if s_ is None and not re.search(r"(?i)brux|bruss", m.group(2)): ailleurs_.append(m.group(2))
                continue
            chez = [s_[1], s_[2], s_[0]]
        if not ti:                                 # la page ne se nomme pas : la première vraie ligne de la carte
            ti = next((l for l in carte.split("\n") if len(l) > 2 and not DATE_SEULE.match(l) and not seances(l, auj)[0] and not re.match(r"(?i)(new |just |sold|free|gratuit|ticket|réserv|info)", l)), "")
        L_ = f["tx"].split("\n"); tn = sans_accent(ti)[:22]
        i0 = next((i for i, l in enumerate(L_) if tn and sans_accent(l).startswith(tn)), None)
        if i0 is None: i0 = next((i for i, l in enumerate(L_) if tn and tn in sans_accent(l)), 0)
        if GENERIQUE.match(ti): ti = precise(ti, L_)
        if re.search(r"(?i)\b(?:met|invites?|avec|with|feat\.?|presents?|pr[ée]sentent?|x|&|de|et|and|en|by|par)$", ti) and i0 + 1 < len(L_) and sans_accent(L_[i0]) == sans_accent(ti) and 1 < len(L_[i0 + 1]) < 50 and not re.search(r"\d{2}|ticket", L_[i0 + 1]): ti += " " + L_[i0 + 1]      # « Kinderfuif met », « Clara! » : le titre continue à la ligne
        i1 = next((i for i in range(i0 + 3, len(L_)) if AUTRES.match(L_[i])), len(L_))
        deb = max(0, i0 - 12)
        garde = [l for i, l in enumerate(L_[deb:i1]) if l not in gab or len(l) <= 3 or re.match(r"^[\d\s:.hu€,-]+$", l) or (abs(i - (i0 - deb)) < 14 and re.search(r"\d{1,2}\s?[h:u]\s?\d{0,2}", l))]
        zone = "\n".join(garde); pos = max(0, zone.find(L_[i0]) if i0 < len(L_) else 0)
        E = {}                                     # (date, minutes) -> fin
        P, W, portes = [], {}, set()
        if f["ld"]:
            for n, a, b, px, *_ in f["ld"]:
                m = re.match(r"(\d{4})-(\d\d)-(\d\d)", a)
                if not m: continue
                try: j0 = dt.date(*map(int, m.groups()))
                except ValueError: continue
                hm = re.search(r"(\d\d):(\d\d)", a[10:]); mn = int(hm.group(1)) * 60 + int(hm.group(2)) if hm else None
                m2 = re.match(r"(\d{4})-(\d\d)-(\d\d)", b); fi = None
                try: fi = dt.date(*map(int, m2.groups())) if m2 else None
                except ValueError: pass
                if mn == 0: mn = None
                if fi and (fi - j0).days > 1: P.append((j0, fi, mn, 0))
                else: E[(j0, mn)] = None
        serie = next(((a, b, mn) for a, b, mn, _ in P if mn is not None), None) if f["ld"] else None
        if serie and (serie[1] - serie[0]).days <= 3:       # trois soirs de suite ; au-delà, on ne sait pas quels jours sont relâche : la période suffit
            a, b, mn = serie; P = []
            for k in range((b - a).days + 1): E[(a + dt.timedelta(days=k), mn)] = None
        elif serie: P = [(*serie, 0)]
        if not serie and not any(mn is not None for _, mn in E):  # rien de structuré, ou une date sans heure : on lit le texte
            s, p = seances(zone, auj, nuit, conf["cat"] in ("Théâtre", "Danse", "Humour", "Opéra", "Famille"))
            tete = lambda a: a < pos + 520
            nues = [x for x in s if x[1] is None and tete(x[3])]
            # « 05.09.2026 / 03.01.2027 » l'une sous l'autre, sans heure : une exposition court de l'une à l'autre
            if (len(nues) == 2 or len(nues) > 2 and nues[2][3] - nues[1][3] > 60) and 5 < (nues[1][0] - nues[0][0]).days < 550 and nues[1][3] - nues[0][3] < 40 and not re.search(r"[a-zA-Z]{4}", re.sub(MOTS_DATE, "", zone[nues[0][3]:nues[1][3]])) and (conf["cat"] == "Expo" or (nues[1][0] - nues[0][0]).days > 45):
                P.append((nues[0][0], nues[1][0], None, nues[0][3])); s = [x for x in s if x not in nues[:2]]
            # une date sans heure au milieu d'une phrase (« le 23 février au Kursaal d'Ostende ») ne vaut rien quand la page donne par ailleurs un jour et une heure
            if any(x[1] is not None for x in s):
                def prose(a):
                    l0 = zone.rfind("\n", 0, a) + 1; l1 = zone.find("\n", a); l = zone[l0:l1 if l1 >= 0 else len(zone)]
                    return len(l) > 90 or len(l.split()) >= 13
                s = [x for x in s if x[1] is not None or not prose(x[3])]
            for j, mn, fi, a, po in s:
                if mn is not None or tete(a):
                    E.setdefault((j, mn), fi); W[(j, mn)] = a
                    if po: portes.add((j, mn))
            P += [x for x in p if tete(x[3]) or x[2] is not None]
        if not E and not P:
            s, p = seances(carte, auj, nuit); E.update({(j, mn): fi for j, mn, fi, a, po in s}); P += p
        if E and not P and len({j for j, _ in E if j >= bas}) <= 14 and all(mn is None for _, mn in E):
            q = heure_seule(zone)
            if q is not None: E = {(j, q): None for j, _ in E}
        # la même date avec et sans heure : celle qui a l'heure l'emporte
        avec = {j for j, mn in E if mn is not None}
        E = {k: v for k, v in E.items() if k[1] is not None or k[0] not in avec}
        if conf["cat"] != "Soirée":
            tard = {j for j, mn in E if mn is not None and mn >= 600}; E = {k: v for k, v in E.items() if not (k[1] is not None and k[1] < 530 and k[0] in tard)}
        if conf.get("portes") and E:               # le Botanique n'écrit que l'ouverture des portes ; à l'approche, « EXPECTED TIMINGS » donne la suite
            suite = [(int(m.group(1)) * 60 + int(m.group(2)), m.group(3)) for m in (re.match(r"(\d\d):(\d\d)\s*[-–:]\s*(.+)$", l) for l in L_[i0:i0 + 40]) if m]
            debut = next((h for h, n_ in suite if not re.search(r"(?i)door|porte|deur|drink|food|bar\b", n_)), None) if len(suite) > 1 else None
            E2 = {}; soir = {h for h, _ in suite} if debut else set()      # portes, première partie, tête d'affiche : une seule soirée, pas trois séances
            for (j, mn), fi in E.items():
                if mn is not None and debut and (0 <= debut - mn <= 150 or mn in soir): E2[(j, debut)] = fi; W[(j, debut)] = W.get((j, mn), 0)
                else:
                    E2[(j, mn)] = fi
                    if mn is not None: portes.add((j, mn))
            E = E2
        oh = ""
        if conf.get("lecteur") == "bm":            # des rubriques bien à elles : la semaine, les jours de fermeture, les dates
            oh = bmusees.horaires(f["tx"], auj); pe = bmusees.periode(f["tx"], auj); pe = pe and (max(pe[0], pe[1] - dt.timedelta(days=540)), pe[1]); S_ = [x for x in bmusees.seances(bmusees.rubrique(f["tx"], "Dates?"), auj) if x[0] >= bas]
            if oh and pe: E, P = {}, [(pe[0], pe[1], bmusees.debut(oh), 0)]
            elif S_:
                E, P, oh = {(d, a): z for d, a, z in S_}, [], ""
                jr = [x for x in S_ if x[1] is not None and x[2] is not None and x[2] - x[1] >= 240]      # ouvert de 9 h à 17 h plusieurs jours : des jours d'ouverture, pas des séances
                if len(jr) >= 3 and len(jr) >= 0.6 * len(S_): oh = bmusees.osm({}, [], S_[:40], auj); E, P = {}, [(pe[0] if pe else S_[0][0], S_[-1][0], jr[0][1], 0)]
        if conf["cat"] != "Festival" and re.match(r"(?i)(?:festival )?no[ëe]l au th[ée][âa]tre(?: 20\d\d)?$", ti): continue      # la page du festival lui-même est lue, spectacle par spectacle
        if conf.get("lecteur") == "moma":          # « Scolaires », « 14/01: », « 10h, 13h30 », « Tout public », « 16/01: », « 18h »
            ti, S_ = moma(f["tx"], auj); E, P, W = {k: None for k in S_}, [], {}
            if not S_ or re.search(conf["ecarte"], f["tx"][:600]): f["frais"] = 5; continue
        Q, partout = {}, None                      # la salle de chaque séance, celle de toute la page
        dt_ = ou.dans_titre(ti, conf["nom"]) if not conf.get("multi") else None
        if chez: partout = tuple([chez[2], chez[0], chez[1]])
        elif dt_ is not None: partout = dt_
        elif not conf.get("multi") and not conf.get("sur_place"):
            s_ = [x for x in seances(f["tx"], auj, nuit, conf["cat"] in ("Théâtre", "Danse", "Humour", "Opéra", "Famille"))[0] if x[1] is not None]; q_, partout = ou.lieux(f["tx"], [x[3] for x in s_], conf["nom"], ti, conf.get("rue", ""))
            for x, y in zip(s_, q_):
                if y is not None and Q.get((x[0], x[1])) in (None, False): Q[(x[0], x[1])] = y
            for n, a, b, px, *lo in f["ld"]:
                y = ou.salle_de(lo[0].split(" | ")[0]) if lo and lo[0] else None
                m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)", a)
                if y is not None and m and Q.get((dt.date(*map(int, m.groups()[:3])), int(m.group(4)) * 60 + int(m.group(5)))) is None: Q[(dt.date(*map(int, m.groups()[:3])), int(m.group(4)) * 60 + int(m.group(5)))] = y
            if partout is None and not any(Q.values()):
                l_ = ou.par_adresse([l for l in f["tx"].split("\n") if l not in gab], conf["lat"], conf["lon"], cherche, situe, conf["nom"], connues=[(v[2], None, v[0], v[1]) for v in (conf.get("salles") or {}).values() if len(v) > 2])
                if l_: partout = (l_[2], l_[0], l_[1])
        m = DATE_TITRE.search(ti)
        if m:
            j_ = MOIS3.get(sans_accent(m.group(2))[:3] if sans_accent(m.group(2))[:4] not in ("juil",) else "juil"); ti = ti[:m.start()].rstrip(" -–|,")
            if j_: k_ = (dt.date(int(m.group(3)), j_, int(m.group(1))), int(m.group(4)) * 60 + int(m.group(5)) // 5 * 5); E, P = {k_: E.get(k_)}, []      # « 10:01 » : une façon de ranger deux fiches de la même heure
        if conf.get("ecoles") is True or conf.get("ecoles") and (age(ti, garde[max(0, i0 - deb - 6):110]) or 99) <= 14: E = {k: v for k, v in E.items() if not scolaire(*k)}
        fut = sorted((k for k in E if bas <= k[0] <= haut), key=lambda k: (k[0], k[1] or 0))
        P = [p for p in P if p[1] >= bas and p[0] <= haut]
        if not P and len(E) == 2 and all(k[1] is None for k in E) and re.search(r"(?im)^expos?(?:itions?)?$", "\n".join(L_[:i0 + 6])) and not re.match(r"(?i)vernissage|finissage|visite", ti):
            a, b = sorted(k[0] for k in E)
            if 5 < (b - a).days < 400: P, E, fut = [(a, b, None, 0)], {}, []      # « Puissantes / vendredi 22 janv. / dimanche 18 avr. » : ouverte du premier au dernier jour
        if conf.get("plage") and P: E, fut = {}, []
        P0 = list(P)
        if P and fut:                              # des séances précises valent mieux que la plage qui les contient
            P = [p for p in P if not any(p[0] <= k[0] <= p[1] for k in fut)]
        tete_ = garde[max(0, i0 - deb - 9):i0 - deb + 14]
        if any(re.match(r"(?i)^\W*(?:appel (?:à|aux) (?:candidatures?|projets?|textes|participation)|open call|call for (?:projects|entries|artists)|oproep)", l) for l in tete_): continue
        etats = lambda L: {k for l in L for k, r_ in (("x", COMPLET), ("a", ANNULE)) if r_.match(l)}
        ec, ef = etats(carte.split("\n")), etats(tete_)
        if "a" in (ef if len(ef) == 1 else set()) | (ec if len(ec) == 1 else set()): continue
        t0_ = min(9, i0 - deb)                      # l'étiquette la plus proche du titre l'emporte
        colle = lambda d_, l: abs(d_) <= 2 and len(fiches) >= 6 and cote[(d_, l.strip())] < 0.6 * len(fiches) and genre([l], "?") != "?"
        et_ = sorted(((abs(k - t0_), l) for k, l in enumerate(tete_) if k != t0_ and not (l.strip() == "Dans" and k + 2 < len(tete_) and re.match(r"\s*[,.;:)]", tete_[k + 2])) and (l not in gab or conf.get("genre_gabarit") or colle(k - t0_, l))), key=lambda x: x[0]) + carte.split("\n")[:8]
        g = genre(et_, conf["cat"]); etiq_ = genre(et_, "?") != "?"      # une étiquette le dit, ou c'est seulement ce que la maison fait d'habitude
        px = next((x[3] for x in f["ld"] if x[3]), None)
        try: px = float(str(px).replace(",", ".")) if px else None
        except ValueError: px = None
        # chaque page répète « Tickets », « Étudiant », « Paspartoe » : ces étiquettes disent à quel tarif est chaque montant. Un montant pris dans une phrase répétée (« un repas pour 5 € ») n'est pas un prix d'entrée.
        i1p = next((i for i in range(i0 + 3, len(L_)) if AUTRES.match(L_[i]) and not re.match(r"(?i)autres? dates?\W*$", L_[i])), len(L_))      # « autres dates », puis le prix : c'est encore le même spectacle
        zones = ([] if conf.get("prix") else [montants_dits(L_[max(0, i0 - 3):i1p], gab)[:200]]) + [montants_dits(L_[max(0, i0 - 25) if conf.get("prix") else deb:i1p], gab)[:170]] + [L_[k:k + 18] for k, l in enumerate(L_) if RUBRIQUE.match(l) and k >= i0][:3]      # en dernier recours, un bloc « Tarifs » en bas de page
        for zone_px in zones:
            net_ = tarifs.lit(zone_px, base_famille(conf, ti), conf.get("prix"))
            if net_ is not None: break
        if net_ is not None and any(g_ in "pn" for _, g_ in tarifs.montants(zone_px)): px = net_              # la page distingue le plein tarif : il l'emporte sur le « lowPrice » des moteurs de recherche
        elif px is None or px > 250:
            tete_px = tarifs.montants(L_[:260]) if net_ is None and g == "Expo" else []; px = min((x for x, g_ in tete_px if g_ == "p"), default=net_)      # le WIELS écrit son prix d'entrée en haut de chaque page
        elif px == int(px): px = int(px)
        if g == "Expo" and px and px >= 30 and not fut: px = None                        # ce qu'on y vend, pas ce qu'on paie pour entrer
        if px and re.search(r"(?i)\bexpo-?vente\b|\bbraderie\b|\bbourse aux\b|\bvide-?(?:dressing|grenier)", ti): px = None      # le prix de ce qu'on y vend
        if px is not None and px == int(px): px = int(px)
        if re.search(r"(?i)\ben scolaire\b|^\W*scolaires?\b|\bscolaires?\W*$", ti): continue
        ti = propre(ti)
        g = genre_titre(ti, g, conf)
        if conf["cat"] == "Expo" and re.search(r"/(?:exhibitions?|expositions?|expos?|tentoonstelling(?:en)?)/", f["u"]): g = "Expo"      # « Soul Witness », au WIELS, n'est pas un concert de soul
        if not ti or FERME.match(ti) or REBUT.match(ti) or re.search(r"(?i)[(\[–—-]\s*(?:\w+\s+)?(?:annul[ée]e?s?|report[ée]e?s?|cancell?ed|geannuleerd)\b", ti): continue
        a_ = [int(x) for x in re.findall(r"(?<![\d(])(20[12]\d)(?!\d)", ti)]
        if a_ and max(a_) < auj.year - (1 if auj.month < 7 else 0): continue          # « Festival 2019 »
        # une nuit à cheval sur deux dates est une seule soirée, pas une période
        if g == "Soirée" or conf["cat"] == "Soirée":
            for a, b, mn, _ in [p for p in P if (p[1] - p[0]).days == 1 and bas <= p[0] <= haut]: E[(a, mn)] = None; fut.append((a, mn))
            P = [p for p in P if (p[1] - p[0]).days != 1]
        base = {"n": ti[:150], "u": f["u"], "c": g}
        if oh: base["oh"] = oh
        if px is not None: base["p"] = px
        if ef == {"x"} or ec == {"x"}: base["x"] = 1
        if conf.get("exige") and not re.search(conf["exige"], zone[:4000]): continue
        if conf.get("multi"):
            if conf.get("ecarte") and re.search(conf["ecarte"], ti + "\n" + "\n".join(tete_)): continue
            m = re.search(r"(?:^|\n)(?:Lieu|Où|Where|Endroit|Adresse du lieu)\s*:?\s*\n([^\n]{3,70})", f["tx"]); q = cherche(f["tx"][m.start():m.start() + 400] if m else f["tx"][:6000]) or cherche(f["tx"][:9000])
            if not q: continue
            nl = m.group(1) if m else ""
            if not nl or re.search(r"\d{4}", nl): nl = conf.get("lieu_defaut") or conf["nom"]
            nl = court(nl); base["l"] = [q[0], q[1], None]; base["_s"] = nl; base["_a"] = q[2]
            if any(l.startswith("Expositions") for l in tete_): g = "Expo"
            elif any(l.startswith("Cours, Stages") for l in tete_): g = "Atelier"
            elif CATS.get(nl) not in (None, "Expo"): g = CATS[nl]
            else: g = "Expo" if P and not fut else "Rencontre"
            if re.search(r"(?i)visites? (?:guid|individ|th[ée]mati|d[ée]couv|combin|adapt|cont[ée]e)|\bwandeling\b|gidsbeurt|\bfree guides?\b|^explore the|^op ontdekking|\btours?\b (?:en|du|de|in|of)|guided tour|highlights tour|rondleiding", ti): g = "Visite"
            elif oh:                                 # une semaine d'ouverture : on y entre quand on veut
                lab = {l for l in f["tx"].split("\n")[:22]}; fete = "Évènements" in lab and "Expositions" not in lab and P and (P[0][1] - P[0][0]).days <= 60
                g = "Atelier" if g == "Atelier" else "Visite" if re.search(r"(?i)wandeling|promenade\b|\bbalade|city walk", ti) else "Festival" if fete and not re.search(r"(?i)visite|wandeling|promenade|nocturne|walk", ti) else "Expo"
            elif re.search(r"(?i)^meet the|talk\b|conférence|lecture|\brencontres?\b", ti): g = "Rencontre"
            elif re.search(r"(?i)concert|quartet|orchest|ensemble|recital|récital|jazz", ti): g = "Concert"
            base["c"] = g
        if base["c"] in ("Concert", "Soirée", "Festival"):
            i_ = next((i for i, l in enumerate(garde) if l == "Évènements"), None) if conf.get("multi") else None
            s_ = styles.lit([l for l in L_[max(0, i0 - 3):i0 + 80] if l not in gab], ti, base.get("_s") or conf["nom"], garde[i_ + 1] if i_ is not None and i_ + 1 < len(garde) else "") if base["c"] == "Concert" else [x for x in styles.lit([l for l in garde[max(0, i0 - deb - 3):40] if l not in gab], "", "")]
            if s_: base["t"] = " ".join(s_)
            elif base["c"] == "Concert":             # aucune étiquette : la présentation dit le style, ou que ce n'est pas un concert
                pr_ = presentation.corps([l for l in L_[i0:i0 + 90] if l not in gab])
                n_ = "Concert" if etiq_ and not conf.get("multi") or re.search(r"(?i)concert|quartet|quatuor|orchest|r[ée]cital|jazz|\blive\b", ti) else presentation.nature(pr_, "Concert")
                if n_ != "Concert": g = base["c"] = n_
                elif presentation.style(pr_): base["t"] = " ".join(presentation.style(pr_))
        a_ = age(ti, [l for l in garde[max(0, i0 - deb - 6):110] if l not in gab], bool(conf.get("multi")))
        if conf.get("multi") and a_ is not None and AGE[3].search(ti) and base["c"] in ("Concert", "Théâtre", "Danse", "Cinéma", "Expo", "Opéra", "Festival") and a_ <= 10: g = base["c"] = "Famille"
        if a_ is not None and base["c"] not in ("Soirée",): base["g"] = a_
        for nom, ll in (conf.get("salles") or {}).items():
            if re.search(nom, zone[:3000] + "\n" + carte, re.I): base["l"] = ll; break
        n_ = 0
        if "l" not in base and not conf.get("sur_place") and not conf.get("multi"):   # « Lieu : KVS BOL » en tête de fiche
            m = re.search(r"(?i)(?:^|\n)(?:lieu|o[uù]|where|waar|locatie|location|salle|place)\s*:?\s*\n?([^\n]{3,60})", zone[:2500]); l = ailleurs(m.group(1), conf) if m else None
            if l is False: continue
            if l: base["l"] = l
        # ouvert de 10 h à 18 h plusieurs jours : des heures d'ouverture, pas des représentations
        jr = {j for j, mn in fut if E[(j, mn)] is not None and mn is not None and mn <= 13 * 60 and E[(j, mn)] - mn >= 240}
        if base["c"] == "Expo" and fut and len(jr) < 3 and not conf.get("multi") and not conf.get("lecteur") and not re.search(r"(?i)vernissage|finissage|\bexpo", ti):
            g = base["c"] = presentation.autour(ti, [l for l in L_[max(0, i0 - 3):i0 + 9] if len(l) <= 70 and (l not in gab or conf.get("genre_gabarit"))], "Expo")      # un jour, une heure, dans un musée : une visite, un atelier, une rencontre, pas l'exposition
        # la page dit souvent elle-même « 17 avr. → 29 août'27 » : la liste de ses jours s'arrête avant, et l'horizon du relevé aussi
        dite = None if conf.get("lecteur") else periode_dite("\n".join(L_[max(0, i0 - 10):i0 + 18]), auj) or (periode_dite("\n".join(L_[i0:i0 + 70]), auj) if base["c"] == "Expo" else None)
        if dite and dite[0] and (dite[1] - dite[0]).days > 550: dite = None
        if len(jr) >= 3 and len(jr) >= 0.6 * len({j for j, _ in fut}):
            tous = {j for (j, mn), fi in E.items() if fi is not None and mn is not None and mn <= 13 * 60 and fi - mn >= 240} | jr; a, b = min(tous), max(tous)
            if dite and dite[1] >= max(jr) - dt.timedelta(days=4): a, b = min(a, dite[0] or a), dite[1]
            if (b - a).days > 550: a = min(jr)
            P = [(a, b, min(mn for j, mn in fut if j in jr), 0)]; fut = []
            if g == conf["cat"] or g == "Concert": g = base["c"] = "Expo"
        elif dite and base["c"] == "Expo" and (dite[1] - max(dite[0] or auj, auj)).days >= 5:
            if P and not fut: P = [(dite[0] or P[0][0], dite[1], P[0][2], 0)]
            elif fut and len(fut) <= 2 and all(mn is None for _, mn in fut): P, fut = [(dite[0] or auj, dite[1], None, 0)], []      # « vendredi 22 janv. / dimanche 18 avr. » : du premier au dernier, pas ces deux jours-là
        elif base["c"] == "Expo" and fut and len(fut) <= 2 and not conf.get("lecteur") and not re.search(r"(?i)vernissage|finissage", ti):      # « Expo du 14.01 au 28.02 / Vernissage : 14.01 > 19:00 »
            pl = next((x for x in P0 if 5 <= (x[1] - x[0]).days < 400 and x[1] >= auj and all(x[0] <= j <= x[1] for j, _ in fut)), None)
            if pl: P, fut = [(pl[0], pl[1], None, 0)], []
        for j, mn in fut[:conf.get("max_seances", 40)]:
            e = dict(base); e["d"] = j.isoformat() + "T" + ("%02d:%02d" % (mn // 60, mn % 60) if mn is not None else "00:00")
            if mn is None: e["h"] = 0
            elif (j, mn) in portes: e["o"] = 1
            if not conf.get("sur_place") and not conf.get("multi"):
                y = Q.get((j, mn)); y = partout if y is None else y
                if isinstance(y, str): ailleurs_.append(y[1:]); continue
                if y is False: continue            # en tournée à Huy ou à Gand
                if y: e["_z"] = 2 if Q.get((j, mn)) else 1                 # la page le dit, à côté de la date ou pour toutes
                if y and chez: e["l"] = [y[1], y[2], y[0]]                 # un orchestre n'a pas de salle à lui : toujours dire laquelle
                elif y and y[0] != conf["nom"] and math.hypot((y[1] - conf["lat"]) * 111200, (y[2] - conf["lon"]) * 70300) > 60: e["l"] = [y[1], y[2], y[0]]
                elif y: e.pop("l", None)
            fi = E[(j, mn)]
            if fi is not None and mn is not None:
                jf = j if fi > mn else j + dt.timedelta(days=1); e["f"] = jf.isoformat() + "T%02d:%02d" % (fi // 60 % 24, fi % 60)
            out.append(e); n_ += 1
        if not n_:
            for a, b, mn, _ in P[:1]:
                if (b - a).days > 550: continue
                if partout is False: continue
                e = dict(base); e["d"] = a.isoformat() + "T" + ("%02d:%02d" % (mn // 60, mn % 60) if mn is not None else "00:00"); e["f"] = b.isoformat() + "T23:59"; e["k"] = 1
                if isinstance(partout, str): ailleurs_.append(partout[1:]); continue
                if partout and partout[0] != conf["nom"] and not conf.get("multi"): e["l"] = [partout[1], partout[2], partout[0]]; e["_z"] = 1
                if mn is None: e["h"] = 0
                out.append(e); n_ += 1
        # une fiche dont tout est passé, ou lointaine, n'a pas besoin d'être relue demain
        f["frais"] = 1 if n_ and min([k[0] for k in fut] or [auj]) <= auj + dt.timedelta(days=9) else 5
        if voir: print("  ", (out[-1]["d"] if n_ else "   —            "), n_, "|", base["n"][:60], "|", g, "|", px, "|", f["u"][-60:], "" if n_ else "| " + " / ".join(garde[max(0, i0 - deb - 3):i0 - deb + 9])[:200])
    vus, net = set(), []
    for e in out:
        k = (sans_accent(e["n"])[:40], e["d"])
        if e["n"] and k not in vus: vus.add(k); net.append(e)
    # « Expat Cinema : La bola negra » et « La bola negra », même salle, même heure : une seule séance
    heure = collections.defaultdict(list)
    for e in net:
        if e.get("h") != 0: heure[e["d"]].append(e)
    double = {id(x) for l in heure.values() for x in l for y in l if x is not y and len(y["n"]) > 5 and len(x["n"]) > len(y["n"]) and x.get("l") == y.get("l") and re.search(r"[:–—-]\s*" + re.escape(sans_accent(y["n"])) + "$", sans_accent(x["n"]))}
    net = [e for e in net if id(e) not in double]
    if ailleurs_: note.append("salles à situer : " + " ; ".join(x[:40] for x in list(dict.fromkeys(ailleurs_))[:6]))
    note.append("%d fiches, %d datées, %.0f s" % (len(fiches), len({e["u"] for e in net}), time.time() - t0))
    return net, note


def par_jour(conf, auj, note):
    """Le Public : le calendrier donne, jour par jour, les pièces et leur heure."""
    c, vrai, h = lire(conf["listes"][0])
    if c != 200: note.append("calendrier -> %s" % c); return [], note
    out, haut = [], auj + dt.timedelta(days=conf.get("jours", 60))
    for q, j in dict.fromkeys(re.findall(r'href="([^"]*calendrier=(20\d\d-\d\d-\d\d))"', h)):
        d = dt.date.fromisoformat(j)
        if not auj <= d <= haut: continue
        c, _, p = lire(urllib.parse.urljoin(vrai, _html.unescape(q)))
        if c != 200: continue
        L_ = texte(arbre(p)).split("\n"); i0 = next((i for i, l in enumerate(L_) if l.startswith("Programmation pour")), None)
        if i0 is None: continue
        t = None
        for i in range(i0 + 1, min(len(L_), i0 + 60)):
            l = L_[i]
            if re.match(r"(?i)réalisé avec|théâtre le public", l): break
            m = re.fullmatch(r"(\d{1,2})\s?[h:]\s?(\d\d)?", l)
            if m and t:
                u = re.search(r'href="([a-z0-9-]{4,})"[^>]*>\s*(?:<[^>]+>\s*)*' + re.escape(_html.escape(t, quote=False))[:30], p)
                e = {"n": propre(t), "u": urllib.parse.urljoin(vrai, u.group(1)) if u else conf["listes"][0], "c": conf["cat"], "d": "%sT%02d:%02d" % (j, int(m.group(1)), int(m.group(2) or 0))}
                out.append(e); t = None
            elif t is None and l not in ("De", "Réserver", "et") and len(l) > 3 and L_[i + 1:i + 2] == ["De"]: t = l
    note.append("%d séances jour par jour" % len(out)); return out, note


def ical(conf, auj, note):
    c, _, t = lire(conf["listes"][0])
    if c != 200 or "BEGIN:VCALENDAR" not in t: note.append("iCal -> %s" % c); return [], note
    out = []; sans = lambda x: _html.unescape(x.replace("\\,", ",").replace("\\;", ";").replace("\\n", "\n").replace("\\N", "\n")).strip()
    for b in t.split("BEGIN:VEVENT")[1:]:
        b = re.sub(r"\r?\n[ \t]", "", b.split("END:VEVENT")[0]); ch = {}
        for l in b.splitlines():
            if ":" in l: k, v = l.split(":", 1); ch.setdefault(k.split(";")[0].upper(), v.strip())
        m = re.match(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d))?", ch.get("DTSTART", "")); f = re.match(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d))?", ch.get("DTEND", "")); ti = propre(sans(ch.get("SUMMARY", "")))
        if not m or not ti: continue
        d0 = dt.date(*map(int, m.groups()[:3])); d1 = dt.date(*map(int, f.groups()[:3])) if f else d0
        if d1 < auj or d0 > auj + dt.timedelta(days=HORIZON): continue
        cats = sans(ch.get("CATEGORIES", "")).split(",")
        e = {"n": ti[:150], "u": ch.get("URL") or conf["listes"][0], "c": genre([x.strip() for x in cats] + ti.split(":")[:1] + ti.split(" ")[:1], conf["cat"]), "d": "%sT%s:%s" % (d0, m.group(4) or "00", m.group(5) or "00")}
        if not m.group(4): e["h"] = 0
        if (d1 - d0).days > 1: e["k"] = 1; e["f"] = d1.isoformat() + "T23:59"
        elif f and f.group(4): e["f"] = "%sT%s:%s" % (d1, f.group(4), f.group(5))
        if e["c"] == "Expo" and not e.get("k") and m.group(4) and f and f.group(4) and d1 == d0 and int(f.group(4)) - int(m.group(4)) <= 3: e["c"] = "Visite"      # une heure devant les trésors du cabinet des estampes
        out.append(e)
    note.append("%d par iCal" % len(out)); return out, note


CP = {"anderlecht": "1070", "auderghem": "1160", "berchem-sainte-agathe": "1082", "etterbeek": "1040", "evere": "1140", "forest": "1190", "ganshoren": "1083", "ixelles": "1050", "jette": "1090", "koekelberg": "1081", "molenbeek-saint-jean": "1080",
      "saint-gilles": "1060", "saint-josse-ten-noode": "1210", "schaerbeek": "1030", "uccle": "1180", "watermael-boitsfort": "1170", "woluwe-saint-lambert": "1200", "woluwe-saint-pierre": "1150"}


def tribe(conf, auj, note):
    """Les sites WordPress qui publient leur calendrier par l'interface ouverte « The Events Calendar »."""
    out, p = [], 1
    while p <= 6:
        c, _, t = lire(conf["listes"][0].rstrip("/") + "/wp-json/tribe/events/v1/events?per_page=50&page=%d&start_date=%s&end_date=%s" % (p, auj.isoformat(), (auj + dt.timedelta(days=HORIZON)).isoformat()))
        if c != 200:
            if p == 1: note.append("interface -> %s" % c)
            break
        try: j = json.loads(t)
        except ValueError: note.append("réponse illisible"); break
        for e in j.get("events") or []:
            ti = propre(re.sub(r"<[^>]+>", "", e.get("title") or "")); d = (e.get("start_date") or "")[:16].replace(" ", "T"); f = (e.get("end_date") or "")[:16].replace(" ", "T")
            if not ti or len(d) < 16: continue
            cats = [_html.unescape(x.get("name", "")) for x in e.get("categories") or []] + [_html.unescape(x.get("name", "")) for x in e.get("tags") or []]
            x = {"n": ti[:150], "u": e.get("url") or conf["listes"][0], "c": genre_titre(ti, genre(cats, conf["cat"]), conf), "d": d}
            if age(ti, cats) is not None: x["g"] = age(ti, cats)
            if x["c"] == "Concert" and styles.lit(cats, ti, conf["nom"]): x["t"] = " ".join(styles.lit(cats, ti, conf["nom"]))
            if any(re.search(r"(?i)annul", s) for s in cats + [ti]): continue
            if not conf.get("multi") and ou.dans_titre(ti, conf["nom"]) is False: continue      # « Le Kings à Liège »
            jours = (dt.date.fromisoformat(f[:10]) - dt.date.fromisoformat(d[:10])).days if len(f) == 16 else 0
            if e.get("all_day") or d.endswith("T00:00"): x["d"] = d[:10] + "T00:00"; x["h"] = 0
            if jours > 1: x["k"] = 1; x["f"] = f[:10] + "T23:59"
            elif len(f) == 16 and f > d and not e.get("all_day"): x["f"] = f
            px = tarifs.lit([_html.unescape(e.get("cost") or "")]);
            if px is not None: x["p"] = px
            v = e.get("venue") or {}
            if conf.get("multi"):                  # une compagnie qui tourne : l'adresse de chaque date, et seulement en Région
                v = v if isinstance(v, dict) else {}; cp = str(v.get("zip") or "").strip(); ad = _html.unescape(str(v.get("address") or "")).strip()
                if not re.fullmatch(r"1[0-2]\d0", cp) or not ad: continue
                m = re.match(r"(\d+\w?)\s*,?\s+(\D.*)$", ad); ad = "%s %s" % (m.group(2), m.group(1)) if m else ad      # « 153 avenue Emile Max »
                q = situe(re.sub(r"[\s,]+(\d+)\s*\w?$", "", ad), (re.search(r"(\d+)\s*\w?$", ad) or [0, "1"])[1], cp)
                if not q: continue
                nl = _html.unescape(str(v.get("venue") or conf["nom"])).strip(); x["l"] = [q[0], q[1], None]; x["_s"] = court(nl[0].upper() + nl[1:]); x["_a"] = "%s, %s" % (ad[0].upper() + ad[1:], cp)
                if conf.get("commune"):
                    if communes.REBUT.search(x["n"]) or any(communes.REBUT.search(c) for c in cats): continue
                    k_ = next((y for y in (ou.salle_de(z) for z in [nl] + re.split(r"\s+[-–|/]\s+|/", nl)) if y), None)
                    if k_: x["l"] = [k_[1], k_[2], None]; x["_s"] = k_[0]
                elif conf["nom"].lower() not in x["n"].lower(): x["n"] = "%s, %s" % (conf["nom"], x["n"])      # « Les Planches », seul, ne dit pas ce qu'on va voir
            elif isinstance(v, dict):                # la salle de chaque date : W:Halll joue aussi à la villa Gay, Escale du Nord à la place Bizet
                g = lambda k: _html.unescape(str(v.get(k) or "")).strip(); cp = g("zip"); vn = re.sub(r"^.*(?:Centre culturel|plusieurs endroits).*$", "", g("venue"))
                if cp and not re.fullmatch(r"1[0-2]\d0", cp): continue
                q = [round(float(v["geo_lat"]), 6), round(float(v["geo_lng"]), 6)] if v.get("geo_lat") and v.get("geo_lng") else None
                cp = cp or CP.get(sans_accent(g("city")), ""); ad = re.sub(r"\s*\([^)]*\)", "", re.sub(r"^(\d+\w?)\s*,?\s+(\D.*)$", r"\2 \1", g("address"))).strip()
                q = q or cherche(ad + (", " + cp if cp else "")) if ad else q
                if q and math.hypot((q[0] - conf["lat"]) * 111200, (q[1] - conf["lon"]) * 70300) > 150:
                    k_ = ou.salle_de(vn) if vn else None; nv = re.split(r"\s*[·(|]\s*", vn)[0].strip()
                    x["l"] = [q[0], q[1], k_[0] if k_ else (vn if nv == conf["nom"] else nv)[:44] or q[2]]; x["_z"] = 2; x["_a"] = ad + (", " + cp if cp else "")
            if x.get("h") == 0 and conf.get("heures_page"):        # Escale du Nord : l'interface dit « toute la journée », la page dit 14:00
                c2, _, h2 = lire(x["u"]); d2 = arbre(h2) if c2 == 200 else None
                if d2 is not None:
                    for b_ in ("script", "style", "nav", "noscript", "header", "footer"):
                        for y in list(d2.iter(b_)): _ote(y)
                    L2 = texte(d2.find(".//body") if d2.find(".//body") is not None else d2).split("\n")[:70]; s2 = [y for y in seances("\n".join(L2), auj)[0] if y[1] is not None and y[0] >= auj]
                    if age(ti, L2) is not None: x["g"] = age(ti, L2)
                    if s2:
                        for y in s2[:20]:
                            z = {k: v for k, v in x.items() if k not in ("h", "k", "f")}; z["d"] = "%sT%02d:%02d" % (y[0], y[1] // 60, y[1] % 60); out.append(z)
                        continue
            out.append(x)
        if p >= int(j.get("total_pages") or 1): break
        p += 1
    note.append("%d par l'interface" % len(out)); return out, note


def programme_cartes(conf, auj, note):
    """Un festival qui tient sur une page : une carte par spectacle, avec sa compagnie, sa salle, ses heures et son âge."""
    c, vrai, h = lire(conf["listes"][0])
    if c != 200: note.append("%s -> %s" % (conf["listes"][0], c)); return [], note
    out, rx, d_ = [], re.compile(conf["motif"] + r"/?$"), arbre(h); H_ = re.compile(r"(?i)^(?:\w{2,4}\.?\s)?(\d{1,2})/(\d{1,2})\s*[-–à]\s*(\d{1,2})[:h](\d\d)$"); perdus = []
    for a in d_.iter("a"):
        u = urllib.parse.urljoin(vrai, a.get("href") or "")
        if not rx.search(chemin(u)): continue
        L = [x.strip() for x in texte(a).split("\n") if x.strip()]; k = next((i for i, l in enumerate(L) if H_.match(l)), None)
        if not k or k < 2: continue
        salle, ti = L[k - 1], propre(L[k - 2]); s = next(((v[2], v[0], v[1]) for n, v in (conf.get("salles") or {}).items() if re.search(n, salle, re.I)), None) or ou.salle_de(salle) or ou.phrase("→ " + salle)
        if not s: perdus.append(salle); continue
        g = age(ti, L[k:]); plein = any(COMPLET.match(l) for l in L[k:])
        for m in filter(None, map(H_.match, L[k:])):
            j = jour_mois(m.group(1), m.group(2), auj)
            if j is None or j < auj or j > auj + dt.timedelta(days=HORIZON): continue
            e = {"n": ti[:150], "u": u, "c": conf["cat"], "d": "%sT%02d:%s" % (j, int(m.group(3)), m.group(4)), "l": [s[1], s[2], None], "_s": s[0], "_z": 2}
            if g is not None: e["g"] = g
            if plein: e["x"] = 1
            out.append(e)
    if perdus: note.append("salles à situer : " + " ; ".join(dict.fromkeys(perdus)))
    note.append("%d séances sur une page" % len(out)); return out, note


def hebdo(conf, auj, note):
    """« Concerts le samedi et le dimanche à 17 h » : une règle écrite sur la page officielle, valable tant que la page la dit."""
    c, _, h = lire(conf["listes"][0])
    if c != 200: note.append("%s -> %s" % (conf["listes"][0], c)); return [], note
    t = re.sub(r"\s+", " ", texte(arbre(re.sub(r"(?s)<(script|style).*?</\1>", "", h))))
    if not re.search(conf["exige"], t, re.I): note.append("la règle n'est plus écrite sur la page"); return [], note
    out = []
    for k in range(conf.get("jours", 45)):
        d = auj + dt.timedelta(days=k)
        if (d.month, d.day) in ((12, 24), (12, 25), (12, 31), (1, 1)): continue
        for j, h_ in conf["regle"]:
            if d.weekday() == j: out.append({"n": conf["titre_hebdo"], "u": conf["listes"][0], "c": conf["cat"], "d": "%sT%s" % (d.isoformat(), h_)})
    note.append("%d dates d'après la règle affichée" % len(out)); return out, note


_MF = "|".join(sorted(MOIS_, key=len, reverse=True))
PERIODES = [      # l'année est obligatoire : « du 20 février au 1er mars » traîne souvent depuis l'édition précédente
    re.compile(r"(?<!\d)(?P<d1>[0-3]?\d)(?:er|st|nd|rd|th)?\s*(?P<m1>" + _MF + r")?\.?\s*(?P<y1>20[2-3]\d)?\s*(?:-|–|—|→|>|&|,|/|au|et|to|tot|until|t/m)\s*(?:(?:[a-z]+\s+)?[0-3]?\d\s*(?:-|–|&|,|et|en|and)\s*)*(?:[a-z]+\s+)?(?P<d2>[0-3]?\d)(?:er|st|nd|rd|th)?\s+(?P<m2>" + _MF + r")\.?,?\s+(?P<y2>20[2-3]\d)(?!\d)"),
    re.compile(r"(?<![a-z])(?P<m1>" + _MF + r")\.?\s+(?P<d1>[0-3]?\d)(?P<y1>)\s*(?:-|–|—|→|to|until)\s*(?:(?P<m2>" + _MF + r")\.?\s+)?(?P<d2>[0-3]?\d),?\s+(?P<y2>20[2-3]\d)(?!\d)")]


def festival(conf, auj, note):
    """Un grand rendez-vous de la ville tient souvent en une page : son nom, ses dates. On n'annonce que ce que la page écrit, année comprise."""
    for u in conf["listes"]:
        c, vrai, h = lire(u)
        if c != 200: note.append("%s -> %s" % (u, c)); continue
        m = metas(arbre(h)); t = sans_accent(re.sub(r"\s+", " ", " ; ".join([texte(arbre(re.sub(r"(?s)<(script|style).*?</\1>", "", h))), m.get("og:title", ""), m.get("og:description", ""), m.get("description", "")]))); P = []
        for k in re.finditer(r"(?<![\d.])([0-3]?\d)\s*(?:-|–|—)\s*([0-3]?\d)[./]([01]?\d)[./](?:20)?([2-3]\d)(?!\d)", t):      # « 15—18.04.27 »
            try: a, b = dt.date(2000 + int(k[4]), int(k[3]), int(k[1])), dt.date(2000 + int(k[4]), int(k[3]), int(k[2]))
            except ValueError: continue
            if 0 < (b - a).days <= conf.get("long", 45) and b >= auj: P.append((k.start(), a, b))
        for rx in ([re.compile(conf["periode"])] if conf.get("periode") else []) + PERIODES:
            for k in rx.finditer(t):
                if conf.get("periode") and rx is not PERIODES[0] and rx is not PERIODES[1]: k = re.match(PERIODES[0], "%s - %s %s %s" % (k[1], k[2], k[3], k[4])) or k
                m2 = MOIS_[k.group("m2") or k.group("m1")]; m1 = MOIS_[k.group("m1")] if k.group("m1") else m2; y2 = int(k.group("y2")); y1 = int(k.group("y1") or (y2 if m1 <= m2 else y2 - 1))
                try: a, b = dt.date(y1, m1, int(k.group("d1"))), dt.date(y2, m2, int(k.group("d2")))
                except ValueError: continue
                if 0 < (b - a).days <= conf.get("long", 45) and b >= auj: P.append((k.start(), a, b))
        if conf.get("jours"):                      # « dimanche 30 mai 2027 », « 16/10/2027 » : un seul jour, ou deux soirs ; on garde les plus répétés
            J = collections.Counter()
            for k in re.finditer(r"(?<![\d/.-])([0-3]?\d)[./-]([01]?\d)[./-](20\d\d)(?!\d)|(?<!\d)([0-3]?\d)(?:er|st|nd|rd|th)?\s+(%s)\w*\.?\s+(20\d\d)" % "|".join(sorted(MOIS_, key=len, reverse=True)), t):
                try: d = dt.date(int(k[3]), int(k[2]), int(k[1])) if k[1] else dt.date(int(k[6]), MOIS_[k[5]], int(k[4]))
                except ValueError: continue
                if d >= auj: J[d] += 1
            l = sorted(d for d, _ in J.most_common(conf["jours"]))
            if not l: note.append("aucun jour à venir"); continue
            if l[0] > auj + dt.timedelta(days=HORIZON): note.append("%s : trop loin encore" % ", ".join(d.isoformat() for d in l)); return [], note
            return [{"n": conf["titre_hebdo"], "u": conf["listes"][0], "c": conf["cat"], "d": d.isoformat() + "T00:00", "h": 0} for d in l], note
        if not P: note.append("aucune période à venir"); continue
        n = collections.Counter((a, b) for _, a, b in P); a, b = max(n, key=lambda q: (n[q], -min(x[0] for x in P if x[1:] == q)))      # la plus répétée, sinon la première
        if a > auj + dt.timedelta(days=HORIZON): note.append("du %s au %s : trop loin encore" % (a, b)); return [], note
        return [{"n": conf["titre_hebdo"], "u": conf["listes"][0], "c": conf["cat"], "d": a.isoformat() + "T00:00", "f": b.isoformat() + "T23:59", "k": 1, "h": 0}], note
    return [], note


SCENE = ("Théâtre", "Danse", "Famille", "Cirque", "Humour", "Opéra", "Concert")


def prix_maison(E, conf, note):
    """Le tarif ordinaire de la maison, lu sur sa page de tarifs, pour les spectacles dont la fiche ne dit rien. Un spectacle nommé sur cette page y a son propre prix ; un soir de fête n'en a pas."""
    t = conf.get("tarif"); L = [e for e in E if t and "p" not in e and not e.get("k") and e["c"] in t.get("genres", SCENE) and not re.search(t.get("sauf", "12-31"), e["d"][5:10])]
    if not L: return 0
    c, vrai, h = lire(t["page"])
    if c != 200: note.append("tarifs -> %s" % c); return 0
    x = re.sub(r"\s+", " ", texte(arbre(re.sub(r"(?s)<(script|style).*?</\1>", "", h))))
    def lu(m):
        k = re.search(m, x); v = float(k.group(1).replace(",", ".")) if k else 0
        return None if not 2 <= v <= 120 else int(v) if v == int(v) else v
    base = lu(t["motif"]); jours = {int(k): lu(m) for k, m in t.get("jours", {}).items()}
    if base is None: note.append("tarif de la maison introuvable sur %s" % t["page"]); return 0
    enfant = lu(t["famille"]) if t.get("famille") else None                  # en famille, la place la moins chère est celle de l'enfant
    for e in L:
        sien = len(e["n"]) > 6 and lu(re.escape(e["n"]) + r"\W{1,6}(\d{1,3}(?:[.,]\d\d)?)(?=\s?[/€])")
        e["p"] = sien or (e["c"] == "Famille" and enfant) or jours.get(dt.date.fromisoformat(e["d"][:10]).weekday()) or base
        if not sien: e["pm"] = 1             # le tarif habituel de la maison : l'app le dit
    return len(L)


def acheve(E, l, auj, rues):
    """Ce qu'il faut encore à chaque séance avant d'être publiée : l'état sorti du titre, la salle, l'adresse, la source."""
    out = []
    for e in E:
        e["n"], et = etat_titre(e["n"])        # l'état écrit dans le titre, quelle que soit la façon dont la salle a été lue
        if et == "a": continue
        if et: e["x"] = 1
        x = e.pop("l", None) or (l["lat"], l["lon"])
        if len(x) > 2 and x[2]: e["b"] = x[2]  # joué ailleurs que chez l'organisateur
        if len(x) > 2 and not e.get("_a"): e["_a"] = rues.get(x[2] or e.get("_s"))
        e.update(q=l["nom"], vu=auj.isoformat(), s=e.pop("_s", None) or l["nom"], lat=x[0], lon=x[1], a=e.pop("_a", None) or ("" if len(x) > 2 else l.get("rue", ""))); out.append(e)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--lieu", help="un ou plusieurs noms, séparés par des |"); ap.add_argument("--manquants", action="store_true", help="seulement les lieux absents de l'agenda publié : un relevé complet par jour suffit aux sites"); ap.add_argument("--voir", action="store_true"); ap.add_argument("--sortie", default=os.path.join(ICI, "recolte.json")); ap.add_argument("--fils", type=int, default=16)
    a = ap.parse_args()
    lieux = json.load(open(os.path.join(ICI, "lieux.json"), encoding="utf-8"))
    SALLES[:] = ou.SALLES[:] = [(l["nom"], re.compile(l["alias"], re.I), l["lat"], l["lon"]) for l in lieux if l.get("alias")] + \
        [(n, re.compile(r, re.I), la, lo) for n, r, la, lo in json.load(open(os.path.join(ICI, "ailleurs.json"), encoding="utf-8"))]
    CATS.update({l["nom"]: l["cat"] for l in lieux}); rues = {l["nom"]: l.get("rue", "") for l in lieux}
    if a.lieu: lieux = [l for l in lieux if any(x.strip().lower() in l["nom"].lower() for x in a.lieu.split("|"))]
    if a.manquants:
        try: la = {e.get("q") for e in json.load(open(os.path.join(ICI, "agenda.json"), encoding="utf-8"))["evenements"]}
        except Exception: la = set()
        lieux = [l for l in lieux if l["nom"] not in la]; print("%d lieux à lire : %s" % (len(lieux), ", ".join(l["nom"] for l in lieux)), flush=True)
    auj = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).date()
    try: cache = json.load(open(CACHE, encoding="utf-8"))
    except Exception: cache = {}
    ev, bilan = [], []
    def un(l):
        try: return recolte(l, auj, cache, a.voir)
        except Exception as e: return [], ["erreur : %r" % e]
    with cf.ThreadPoolExecutor(a.fils) as ex: res = list(ex.map(un, lieux))
    for tour in range(2):                         # un site muet à cet instant (maintenance de nuit) a droit à deux autres essais, plus tard
        muets = [i for i, (E, n) in enumerate(res) if not E and any(re.search(r"injoignable|-> (?:-1|0|5\d\d)\b", x) for x in n)]      # une panne, pas un refus : 202, 403 et 429 veulent dire non
        if not muets or a.lieu: break
        print("nouvel essai dans %d s : %s" % (240 * (tour + 1), ", ".join(lieux[i]["nom"] for i in muets)), flush=True); time.sleep(240 * (tour + 1))
        with cf.ThreadPoolExecutor(a.fils) as ex:
            for i, r in zip(muets, ex.map(un, [lieux[i] for i in muets])): res[i] = r if r[0] else res[i]
    if True:
        for l, (E, n) in zip(lieux, res):
            prix_maison(E, l, n)
            ev += acheve(E, l, auj, rues)
            bilan.append({"salle": l["nom"], "n": len(E), "lus": len(E), "secondes": 0, "soucis": [] if E else n, "moteur": "fiches"})
            print("%-34s %4d  %s" % (l["nom"][:34], len(E), " ; ".join(n))[:170], flush=True)
    vieux = (auj - dt.timedelta(days=12)).isoformat()
    json.dump({k: v for k, v in cache.items() if v.get("lu", "") >= vieux}, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    ev.sort(key=lambda e: (e["d"], e["s"]))
    json.dump({"releve": auj.isoformat(), "partiel": bool(a.lieu or a.manquants), "salles": bilan, "evenements": ev}, open(a.sortie, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("-" * 60); print("%d événements, %d salles sur %d" % (len(ev), sum(1 for b in bilan if b["n"]), len(bilan)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

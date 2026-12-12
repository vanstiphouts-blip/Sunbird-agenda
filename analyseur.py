#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analyse le site d'un lieu culturel et dit s'il peut rejoindre le relevé.

    python3 analyseur.py https://www.bozar.be
    python3 analyseur.py https://exemple.be/agenda --nom "Le Lieu" --categorie Concert
    python3 analyseur.py https://exemple.be --ajouter          # l'inscrit dans salles.json

Il ne se contente pas de dire « ça a l'air lisible » : il **importe l'agrégateur** et lance
un vrai moissonnage avec la configuration qu'il propose. Le verdict porte donc un nombre
d'événements réellement extraits, pas une promesse.

Quatre pistes, de la meilleure à la pire :

    ical       une seule adresse rend tout l'agenda            — idéal
    schema     un Event schema.org sur la fiche de chaque date — solide
    attributs  les dates dans des attributs HTML               — tenable
    rien       il faudrait un analyseur écrit à la main        — on s'abstient

Un lieu qui refuse les accès automatisés (403, ou robots.txt qui l'interdit) est écarté
sans discussion et sans contournement.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import agregateur as AG          # noqa: E402  — on valide avec le moteur réel

# La racine vient en dernier : beaucoup de sites y redirigent vers une autre langue,
# et on préfère la page française quand elle existe.
CHEMINS = ["/fr/agenda", "/agenda", "/fr/programme", "/programme", "/fr/program",
           "/program", "/fr/calendrier", "/calendrier", "/fr/evenements", "/evenements",
           "/fr/spectacles", "/spectacles", "/fr/concerts", "/concerts", "/en/calendar",
           "/en/agenda", "/en/events", "/nl/agenda", "/nl/programma", "/fr", "", "/"]

PAGINATIONS = ["?page=%d", "&page=%d", "?p=%d", "/page/%d", "?start=%d", "?offset=%d"]


def racine_de(u):
    p = urllib.parse.urlparse(u)
    return "%s://%s" % (p.scheme or "https", p.netloc)


def lire(u, n=900000):
    """Passe par l'agrégateur : même agent utilisateur, même respect de robots.txt."""
    return AG.lire(u, n)


# ----------------------------------------------------------------- pistes

def cherche_ical(url, html):
    cands = [url.rstrip("/") + "/?ical=1", url.rstrip("/") + "/?outlook-ical=1"]
    racine = racine_de(url)
    for m in re.findall(r'href=["\']([^"\']*(?:ical|\.ics)[^"\']*)["\']', html, re.I)[:8]:
        cands.append(m if m.startswith("http")
                     else racine + (m if m.startswith("/") else "/" + m))
    for c in dict.fromkeys(cands):
        code, _, t = lire(c, 400000)
        if code == 200 and "BEGIN:VCALENDAR" in t and t.count("BEGIN:VEVENT") >= 2:
            return c, t.count("BEGIN:VEVENT")
    return None, 0


def sitemap_urls(racine):
    out, vus = [], set()
    depart = []
    code, _, r = lire(racine + "/robots.txt", 60000)
    if code == 200:
        depart += re.findall(r'(?im)^\s*sitemap:\s*(\S+)', r)
    depart += [racine + x for x in ("/sitemap.xml", "/sitemap_index.xml")]
    for u in depart:
        if u in vus:
            continue
        vus.add(u)
        code, _, t = lire(u, 2500000)
        if code != 200 or "<loc" not in t:
            continue
        loc = re.findall(r'<loc>\s*([^<\s]+)\s*</loc>', t)
        if "<sitemapindex" in t:
            interessants = [x for x in loc if re.search(
                r'(event|agenda|program|concert|spectacle|activit|expo)', x, re.I)] or loc[:5]
            for sm in interessants[:8]:
                c2, _, t2 = lire(sm, 2500000)
                if c2 == 200:
                    out += re.findall(r'<loc>\s*([^<\s]+)\s*</loc>', t2)
        else:
            out += loc
        if out:
            break
    return out


def formes_de_liens(html, racine):
    """Regroupe les liens internes par forme et rend les plus plausibles comme fiches."""
    liens = []
    for x in re.findall(r'href="([^"#?]{6,150})"', html):
        if x.startswith(racine):
            x = x[len(racine):]
        if x.startswith("/"):
            liens.append(x)
    gab = {}
    for x in liens:
        k = re.sub(r'/\d+(?=/|$)', '/<n>', x)
        k = re.sub(r'/[a-z0-9]{5,}-[a-z0-9-]{3,}', '/<slug>', k)
        k = re.sub(r'/[A-Za-z0-9]{15,}', '/<id>', k)
        gab.setdefault(k, []).append(x)
    out = []
    for k, v in gab.items():
        if len(v) < 3 or "<" not in k:
            continue
        if re.search(r'/(assets|sites|themes|static|wp-|files|css|js|img|image|user|tag|'
                     r'categor|search|node)', k):
            continue
        out.append((len(v), k.strip("/").count("/"), k, sorted(set(v))))
    out.sort(key=lambda t: (-t[0], -t[1]))
    return out[:5]


def motif_de(gabarit):
    m = re.escape(gabarit)
    m = m.replace(re.escape("/<n>"), "/\\d+")
    m = m.replace(re.escape("/<slug>"), "/[a-z0-9][a-z0-9-]{3,}")
    m = m.replace(re.escape("/<id>"), "/[A-Za-z0-9]{15,}")
    return m


def pagination(url, motif, racine, liens_p1):
    """Trouve la forme de pagination qui rend de nouveaux liens, et jusqu'où elle va."""
    for gab in PAGINATIONS:
        sep = gab
        if "?" in url and gab.startswith("?"):
            sep = "&" + gab[1:]
        essai = url + (sep % 2)
        code, vrai, h = lire(essai)
        if code != 200 or not h:
            continue
        n2 = set(re.findall(r'href="(?:%s)?(%s)"' % (re.escape(racine), motif), h))
        neufs = n2 - set(liens_p1)
        if len(neufs) < 2:
            continue
        # jusqu'où ? on avance par pas de 4 jusqu'à une page sans rien de neuf
        vus, pages = set(liens_p1) | n2, 2
        for p in range(3, 41):
            code3, _, h3 = lire(url + (sep % p))
            if code3 != 200:
                break
            n3 = set(re.findall(r'href="(?:%s)?(%s)"' % (re.escape(racine), motif), h3))
            if not (n3 - vus):
                break
            vus |= n3
            pages = p
            time.sleep(0.4)
        return url + sep, pages + 1, len(vus)
    return None, 1, len(liens_p1)


def examine_fiche(u):
    """Rend ('schema'|'attributs'|None, détail) pour une fiche d'événement."""
    code, _, h = lire(u)
    if code != 200 or not h:
        return None, "fiche %s" % (code or "injoignable")
    e = AG.evenement_depuis_ld(h)
    if e:
        return "schema", "%s \u2014 %s" % (e["nom"][:46], e["debut"])
    cpt = {}
    for a, v in re.findall(r'(data-[a-z-]*(?:date|start|time)[a-z-]*)="(20\d\d-[01]\d-[0-3]\d[^"]*)"', h):
        cpt[a] = cpt.get(a, 0) + 1
    if cpt:
        attr = max(cpt.items(), key=lambda t: t[1])[0]
        t = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        titre = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t.group(1))).strip() if t else ""
        return "attributs", "%s \u00d7%d, titre « %s »" % (attr, cpt[attr], titre[:40])
    return None, "ni schema.org ni attributs de date"


# ----------------------------------------------------------------- programme

def analyse(url, nom, categorie):
    racine = racine_de(url)
    rap = {"url": url, "racine": racine, "nom": nom, "categorie": categorie}

    # 1. la page d'agenda. On essaie aussi l'autre forme du domaine : beaucoup de sites
    # ne répondent que sur « www », d'autres que sans — et un « introuvable » dû à ça
    # ferait passer un lieu moissonnable pour un mur.
    hote = urllib.parse.urlparse(racine).netloc
    autre = racine.replace("://www.", "://") if hote.startswith("www.") \
        else racine.replace("://", "://www.")
    racines = [racine] + ([autre] if autre != racine else [])
    liste, html = None, ""
    donnee = url if urllib.parse.urlparse(url).path.strip("/") else None
    essais = ([url] if donnee else []) + [r + ch for ch in CHEMINS for r in racines]
    for essai in essais:
        code, vrai, h = lire(essai)
        if code == 403:
            rap["verdict"] = "refus"
            rap["pourquoi"] = "le site répond 403 aux accès automatisés"
            return rap
        if code == -1:
            rap["verdict"] = "refus"
            rap["pourquoi"] = "robots.txt interdit cette adresse"
            return rap
        if code == 200 and len(h) > 3000:
            liste, html = vrai, h
            rap["racine"] = racine = re.sub(r'(https?://[^/]+).*', r'\1', vrai)
            break
    if not liste:
        rap["verdict"] = "introuvable"
        rap["pourquoi"] = "aucune page d'agenda n'a répondu"
        return rap
    rap["liste"] = liste

    # 2. un flux complet ?
    flux, n = cherche_ical(liste, html)
    if flux:
        rap.update({"methode": "ical", "flux": flux, "indice": "%d VEVENT" % n})
        return rap

    # 3. des fiches : d'abord par les liens de la page, sinon par le sitemap
    racine_l = re.sub(r'(https?://[^/]+).*', r'\1', liste)
    cands = formes_de_liens(html, racine_l)
    essais = []
    for _, _, gab, ex in cands:
        essais.append((motif_de(gab), [racine_l + x for x in ex[:3]], gab, ex))
    if not essais:
        sm = sitemap_urls(racine_l)
        rap["sitemap"] = len(sm)
        par_forme = {}
        for u in sm:
            p = urllib.parse.urlparse(u).path
            k = re.sub(r'/[a-z0-9][a-z0-9-]{4,}(?=/|$)', '/<slug>', p)
            par_forme.setdefault(k, []).append(u)
        for k, v in sorted(par_forme.items(), key=lambda t: -len(t[1]))[:4]:
            if len(v) >= 4:
                essais.append((motif_de(k), v[:3], k, [urllib.parse.urlparse(x).path for x in v]))

    for motif, exemples, gab, tous in essais:
        for u in exemples:
            quoi, det = examine_fiche(u)
            if not quoi:
                continue
            rap.update({"methode": quoi, "motif": motif, "gabarit": gab,
                        "exemple": u, "indice": det})
            liens_p1 = [x if x.startswith("/") else urllib.parse.urlparse(x).path for x in tous]
            gabarit, pages, total = pagination(liste, motif, racine_l, liens_p1)
            rap["listes"] = [gabarit or liste]
            rap["pages"] = pages
            rap["liens"] = total
            if quoi == "attributs":
                m = re.search(r'(data-[a-z-]+)', det)
                rap["date_attribut"] = m.group(1) if m else "data-start-date"
                code, _, h = lire(u)
                rap["classe_exclue"] = "is-past" if "is-past" in h else None
            return rap
    rap["verdict"] = "rien"
    rap["pourquoi"] = ("aucune fiche ne porte de données structurées ; il faudrait un "
                       "analyseur écrit à la main pour ce site")
    return rap


def entree(rap):
    e = {"nom": rap["nom"], "categorie": rap.get("categorie") or "",
         "rue": rap.get("rue", ""), "ville": rap.get("ville", "Bruxelles"),
         "lat": rap.get("lat"), "lon": rap.get("lon"), "methode": rap["methode"]}
    if rap["methode"] == "ical":
        e["flux"] = rap["flux"]
        e["listes"] = [rap["liste"]]
    else:
        e["listes"] = rap["listes"]
        e["pages"] = rap["pages"]
        e["motif"] = rap["motif"]
        e["max_fiches"] = min(160, max(40, rap.get("liens", 40) + 10))
        if rap["methode"] == "attributs":
            e["date_attribut"] = rap.get("date_attribut", "data-start-date")
            if rap.get("classe_exclue"):
                e["classe_exclue"] = rap["classe_exclue"]
    return e


def main():
    ap = argparse.ArgumentParser(description="Analyse un site de lieu culturel.")
    ap.add_argument("url")
    ap.add_argument("--nom", help="nom affiché ; déduit du domaine à défaut")
    ap.add_argument("--categorie", default="", help="Concert, Théâtre, Exposition…")
    ap.add_argument("--rue", default="", help="adresse, pour le géocodage")
    ap.add_argument("--ville", default="Bruxelles")
    ap.add_argument("--ajouter", action="store_true",
                    help="inscrire dans salles.json si l'essai est concluant")
    a = ap.parse_args()

    url = a.url if a.url.startswith("http") else "https://" + a.url
    nom = a.nom or urllib.parse.urlparse(url).netloc.replace("www.", "").split(".")[0].title()

    print("Analyse de %s" % url)
    print("-" * 74)
    rap = analyse(url, nom, a.categorie)
    rap["rue"], rap["ville"] = a.rue, a.ville

    if rap.get("verdict"):
        print("VERDICT : %s" % rap["verdict"].upper())
        print("   %s" % rap["pourquoi"])
        if rap["verdict"] == "refus":
            print("   On n'insiste pas et on ne contourne pas.")
        return 2

    print("page d'agenda  %s" % rap["liste"])
    print("méthode        %s" % rap["methode"])
    print("indice         %s" % rap.get("indice", ""))
    if rap["methode"] != "ical":
        print("motif          %s" % rap["motif"])
        print("pagination     %s, %d page(s), %d liens"
              % (rap["listes"][0], rap["pages"], rap.get("liens", 0)))

    # L'essai réel : on moissonne avec la configuration proposée.
    e = entree(rap)
    if e["lat"] is None and e["rue"]:
        e["lat"], e["lon"] = AG.geocode(e)
    print("-" * 74)
    print("Essai de moissonnage avec cette configuration…")
    evs, soucis = AG.moissonne(e)
    evs = AG.replie_series(evs)
    print("   %d événement(s) extrait(s)%s"
          % (len(evs), ("  [%s]" % "; ".join(soucis)) if soucis else ""))
    for x in evs[:4]:
        print("      %s  %s" % (x["debut"][:16], x["nom"][:52]))
    print("-" * 74)
    print(json.dumps(e, ensure_ascii=False, indent=1))

    if not evs:
        print("\nRien n'a été extrait : on n'inscrit pas une salle muette.")
        return 1
    if a.ajouter:
        chemin = os.path.join(ICI, "salles.json")
        salles = json.load(open(chemin, encoding="utf-8"))
        if any(s["nom"] == e["nom"] for s in salles):
            print("\n« %s » est déjà dans salles.json : rien à faire." % e["nom"])
            return 0
        salles.append(e)
        json.dump(salles, open(chemin, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("\nInscrite dans salles.json. Elle entrera au relevé de demain matin.")
    else:
        print("\nRelancez avec --ajouter pour l'inscrire dans salles.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

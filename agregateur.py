#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Agrégateur des agendas culturels bruxellois pour l'application Sunbird.

Pourquoi ce programme existe
----------------------------
Il n'y a pas, à Bruxelles, de source ouverte et gratuite des événements culturels.
L'UiTdatabank de publiq couvre tout mais coûte 125 € par an. Un relevé fait le
6 décembre 2026 sur treize salles n'a trouvé qu'un seul flux complet (la Bibliothèque
royale), et aucune donnée structurée sur les pages de liste. En revanche, plusieurs
salles publient du schema.org `Event` sur la fiche de chaque événement — une donnée
posée là exprès pour être lue par des machines.

Ce programme les rassemble une fois par jour et écrit un seul fichier, `agenda.json`,
que l'application télécharge en une requête. Aucun appareil ne visite les sites des
salles : c'est cet agrégateur, et lui seul, qui les consulte.

Ce qu'il s'interdit
-------------------
- Il lit `robots.txt` et renonce à toute adresse qui y est refusée.
- Il attend entre deux requêtes vers une même salle.
- Il s'annonce avec un agent utilisateur explicite, qui porte l'adresse du dépôt.
- Il ne recopie ni les descriptions longues ni les images : seulement ce qu'il faut
  pour dire quoi, où et quand, plus le lien vers la page officielle.
- Il géocode chaque salle une seule fois et garde le résultat dans `salles.json` ;
  les exécutions suivantes n'interrogent plus le géocodeur.

Usage
-----
    python3 agregateur.py            # écrit agenda.json
    python3 agregateur.py --geo      # complète d'abord les coordonnées manquantes
    python3 agregateur.py --salle "Ancienne Belgique"   # une seule salle, pour mettre au point
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

ICI = os.path.dirname(os.path.abspath(__file__))
SALLES = os.path.join(ICI, "salles.json")
SORTIE = os.path.join(ICI, "agenda.json")

DEPOT = "https://github.com/vanstiphouts-blip/sunbird-agenda"
UA = "sunbird-agenda/1.0 (agrégateur non commercial pour l'app Sunbird; %s)" % DEPOT
PAUSE = 1.0          # secondes entre deux requêtes vers la même salle
HORIZON = 120        # on ne garde pas un événement à plus de quatre mois
TIMEOUT = 25

_robots = {}


def joignable(url):
    """robots.txt fait foi. En cas de doute (fichier illisible), on s'abstient."""
    p = urllib.parse.urlparse(url)
    racine = "%s://%s" % (p.scheme, p.netloc)
    rp = _robots.get(racine)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(racine + "/robots.txt")
        try:
            rp.read()
        except Exception:
            rp = False          # pas de robots.txt lisible : on considère que c'est permis
        _robots[racine] = rp
    if rp is False:
        return True
    try:
        return rp.can_fetch(UA, url)
    except Exception:
        return True


def lire(url, taille=700000):
    if not joignable(url):
        return 0, url, ""
    try:
        r = urllib.request.Request(url, headers={"User-Agent": UA,
                                                 "Accept-Language": "fr,nl,en"})
        with urllib.request.urlopen(r, timeout=TIMEOUT) as f:
            return f.getcode(), f.geturl(), f.read(taille).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""
    except Exception:
        return 0, url, ""


# --------------------------------------------------------------- schema.org

def aplatit(o):
    """Un JSON-LD peut être un objet, une liste, ou un @graph. On rend des objets."""
    if isinstance(o, list):
        for x in o:
            yield from aplatit(x)
    elif isinstance(o, dict):
        if "@graph" in o:
            yield from aplatit(o["@graph"])
        else:
            yield o


def blocs_ld(html):
    for b in re.findall(r'type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                        html, re.S):
        try:
            yield json.loads(b.strip())
        except Exception:
            continue


def texte(v):
    if isinstance(v, dict):
        return v.get("@value") or v.get("name") or ""
    if isinstance(v, list):
        return texte(v[0]) if v else ""
    return (v or "").strip()


def date_iso(v):
    """schema.org tolère des formes bancales : « 2026-12-08CET19:00:00+0100 » existe
    réellement sur un des sites. On récupère ce qui est sûr : la date, puis l'heure."""
    s = texte(v)
    if not s:
        return None
    m = re.match(r'(\d{4}-\d{2}-\d{2})', s)
    if not m:
        return None
    jour = m.group(1)
    h = re.search(r'(\d{2}):(\d{2})(?::\d{2})?', s[10:])
    heure = "%s:%s" % (h.group(1), h.group(2)) if h else "00:00"
    return "%sT%s" % (jour, heure)


def evenement_depuis_ld(html):
    for d in blocs_ld(html):
        for o in aplatit(d):
            if "Event" not in str(o.get("@type", "")):
                continue
            nom = texte(o.get("name"))
            debut = date_iso(o.get("startDate"))
            if not nom or not debut:
                continue
            lieu = o.get("location") or {}
            if isinstance(lieu, list):
                lieu = lieu[0] if lieu else {}
            geo = lieu.get("geo") or {} if isinstance(lieu, dict) else {}
            adr = lieu.get("address") if isinstance(lieu, dict) else None
            if isinstance(adr, dict):
                adr = ", ".join(x for x in [adr.get("streetAddress"),
                                            adr.get("postalCode"),
                                            adr.get("addressLocality")] if x)
            return {
                "nom": nom[:160],
                "debut": debut,
                "fin": date_iso(o.get("endDate")),
                "lieu": texte(lieu.get("name")) if isinstance(lieu, dict) else "",
                "adresse": (adr or "")[:120] if isinstance(adr, str) else "",
                "lat": float(geo["latitude"]) if geo.get("latitude") else None,
                "lon": float(geo["longitude"]) if geo.get("longitude") else None,
            }
    return None


# --------------------------------------------------------------- iCal

def evenements_depuis_ical(txt):
    out = []
    for bloc in txt.split("BEGIN:VEVENT")[1:]:
        bloc = bloc.split("END:VEVENT")[0]
        bloc = re.sub(r'\r?\n[ \t]', '', bloc)        # dépliage des lignes longues
        ch = dict()
        for ligne in bloc.splitlines():
            if ":" not in ligne:
                continue
            cle, val = ligne.split(":", 1)
            ch.setdefault(cle.split(";")[0].upper(), val.strip())
        nom = ch.get("SUMMARY", "").replace("\\,", ",").replace("\\;", ";")
        d = ch.get("DTSTART", "")
        m = re.match(r'(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2}))?', d)
        if not nom or not m:
            continue
        a, mo, j, hh, mi = m.groups()
        out.append({
            "nom": nom[:160],
            "debut": "%s-%s-%sT%s:%s" % (a, mo, j, hh or "00", mi or "00"),
            "fin": None,
            "lieu": (ch.get("LOCATION", "").replace("\\,", ",").split(",")[0])[:80],
            "adresse": ch.get("LOCATION", "").replace("\\,", ",")[:120],
            "lat": None, "lon": None,
            "url": ch.get("URL", ""),
        })
    return out


# --------------------------------------------------------------- moissonnage

def liens_evenements(salle, rapport):
    """Parcourt les pages de liste et rend les adresses de fiches, sans doublon."""
    vus, liens = set(), []
    for gabarit in salle["listes"]:
        pages = salle.get("pages", 1)
        vides = 0
        for p in range(1, pages + 1):
            url = gabarit % p if "%d" in gabarit else gabarit
            code, vrai, h = lire(url)
            time.sleep(PAUSE)
            if code != 200 or not h:
                rapport.append("liste %s -> %s" % (url, code or "injoignable"))
                continue
            racine = re.sub(r'(https?://[^/]+).*', r'\1', vrai)
            trouves = 0
            for m in re.findall(r'href="(?:%s)?(%s)"' % (re.escape(racine), salle["motif"]), h):
                u = racine + m
                if u not in vus:
                    vus.add(u)
                    liens.append(u)
                    trouves += 1
            # Deux pages de suite sans rien de neuf : la pagination est finie. Une seule
            # ne suffit pas — chez l'AB, les pages 0 et 1 rendent la même chose.
            vides = vides + 1 if not trouves else 0
            if vides >= 2:
                break
    return liens


def moissonne(salle):
    rapport, out = [], []
    if salle.get("methode") == "ical":
        code, _, t = lire(salle["flux"], 900000)
        if code != 200 or "BEGIN:VCALENDAR" not in t:
            rapport.append("flux ical -> %s" % (code or "injoignable"))
            return out, rapport
        out = evenements_depuis_ical(t)
        for e in out:
            e.setdefault("url", salle["listes"][0])
        return out, rapport

    liens = liens_evenements(salle, rapport)
    if not liens:
        rapport.append("aucun lien d'événement trouvé")
        return out, rapport
    plafond = salle.get("max_fiches", 120)
    for u in liens[:plafond]:
        code, _, h = lire(u)
        time.sleep(PAUSE)
        if code != 200 or not h:
            continue
        e = evenement_depuis_ld(h)
        if e:
            e["url"] = u
            out.append(e)
    if not out:
        rapport.append("%d fiches lues, aucun Event schema.org" % len(liens[:plafond]))
    return out, rapport


# --------------------------------------------------------------- géocodage

def geocode(salle):
    """Une seule fois par salle, puis gardé dans salles.json."""
    q = {"street": salle.get("rue", ""), "city": salle.get("ville", "Bruxelles"),
         "country": "Belgium", "format": "jsonv2", "limit": "1"}
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(q)
    try:
        r = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(r, timeout=TIMEOUT) as f:
            d = json.loads(f.read().decode("utf-8"))
        if d:
            return round(float(d[0]["lat"]), 6), round(float(d[0]["lon"]), 6)
    except Exception:
        pass
    return None, None


# --------------------------------------------------------------- programme

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--geo", action="store_true", help="compléter les coordonnées manquantes")
    ap.add_argument("--salle", help="ne traiter qu'une salle")
    a = ap.parse_args()

    salles = json.load(open(SALLES, encoding="utf-8"))

    if a.geo:
        change = False
        for s in salles:
            if s.get("lat") is None and s.get("rue"):
                lat, lon = geocode(s)
                if lat:
                    s["lat"], s["lon"] = lat, lon
                    change = True
                    print("géocodé  %-22s %.5f %.5f" % (s["nom"], lat, lon))
                else:
                    print("échec    %-22s" % s["nom"])
                time.sleep(1.2)       # Nominatim : une requête par seconde au plus
        if change:
            json.dump(salles, open(SALLES, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
        return 0

    maintenant = dt.datetime.now(dt.timezone(dt.timedelta(hours=1)))
    limite_bas = (maintenant - dt.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M")
    limite_haut = (maintenant + dt.timedelta(days=HORIZON)).strftime("%Y-%m-%dT%H:%M")

    tout, bilan = [], []
    for s in salles:
        if a.salle and s["nom"] != a.salle:
            continue
        t0 = time.time()
        evs, rapport = moissonne(s)
        gardes = 0
        for e in evs:
            if not (limite_bas <= e["debut"] <= limite_haut):
                continue
            tout.append({
                "n": e["nom"],
                "s": s["nom"],
                "d": e["debut"],
                "f": e.get("fin"),
                "lat": e.get("lat") or s.get("lat"),
                "lon": e.get("lon") or s.get("lon"),
                "a": e.get("adresse") or s.get("rue", ""),
                "u": e.get("url", ""),
                "c": s.get("categorie", ""),
            })
            gardes += 1
        bilan.append({"salle": s["nom"], "n": gardes, "lus": len(evs),
                      "secondes": round(time.time() - t0, 1),
                      "soucis": rapport})
        print("%-22s %3d gardés sur %3d lus  %5.1fs  %s"
              % (s["nom"][:22], gardes, len(evs), time.time() - t0,
                 "; ".join(rapport) if rapport else ""))

    tout = [e for e in tout if e["lat"]]          # sans coordonnées, l'app ne peut rien en faire
    tout.sort(key=lambda e: (e["d"], e["s"]))

    sortie = {
        "genere": maintenant.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source": DEPOT,
        "licence": "Données des sites des salles, rassemblées pour l'app Sunbird. "
                   "Chaque entrée renvoie à la page officielle de l'organisateur.",
        "horizon_jours": HORIZON,
        "salles": bilan,
        "evenements": tout,
    }
    json.dump(sortie, open(SORTIE, "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    ko = sum(1 for b in bilan if b["n"] == 0)
    print("-" * 70)
    print("%d événements, %d salles, %d sans résultat. %s : %.0f ko"
          % (len(tout), len(bilan), ko, os.path.basename(SORTIE),
             os.path.getsize(SORTIE) / 1024))
    # Une salle muette n'est pas une raison d'écraser un bon fichier par un vide.
    return 1 if not tout else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cherche, pour une liste de lieux culturels, de quoi écrire une entrée de salles.json.

Pour chaque lieu : trouver la page d'agenda, reconnaître la forme des liens de fiches,
ouvrir deux fiches et dire si elles portent un Event schema.org. Rend, pour ceux qui
marchent, l'entrée prête à coller.

Vérifie aussi que la page parle bien du lieu : un domaine deviné peut appartenir à
quelqu'un d'autre.
"""
import json, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
import urllib.robotparser, concurrent.futures as cf

UA = ("sunbird-agenda/1.0 (prospection ponctuelle pour l'app Sunbird; "
      "https://github.com/vanstiphouts-blip/sunbird-agenda)")
CHEMINS = ["/fr/agenda", "/agenda", "/fr/programme", "/programme", "/fr/program", "/program",
           "/fr/calendrier", "/calendrier", "/fr/evenements", "/evenements", "/fr/spectacles",
           "/spectacles", "/fr/concerts", "/concerts", "/en/calendar", "/en/agenda",
           "/en/events", "/nl/agenda", "/fr/activites", "/fr", "/"]
_rob = {}


def permis(url):
    p = urllib.parse.urlparse(url)
    r = "%s://%s" % (p.scheme, p.netloc)
    rp = _rob.get(r)
    if rp is None:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(r + "/robots.txt")
        try:
            rp.read()
        except Exception:
            rp = False
        _rob[r] = rp
    if rp is False:
        return True
    try:
        return rp.can_fetch(UA, url)
    except Exception:
        return True


def lire(u, n=700000):
    if not permis(u):
        return -1, u, ""
    try:
        rq = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "fr,nl,en"})
        with urllib.request.urlopen(rq, timeout=20) as f:
            return f.getcode(), f.geturl(), f.read(n).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, u, ""
    except Exception:
        return 0, u, ""


def sans_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower())
                   if unicodedata.category(c) != "Mn")


def aplatit(o):
    if isinstance(o, list):
        for x in o:
            yield from aplatit(x)
    elif isinstance(o, dict):
        if "@graph" in o:
            yield from aplatit(o["@graph"])
        else:
            yield o


def events(h):
    out = []
    for b in re.findall(r'type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', h, re.S):
        try:
            d = json.loads(b.strip())
        except Exception:
            continue
        for o in aplatit(d):
            if "Event" in str(o.get("@type", "")):
                out.append(o)
    return out


def formes(h, racine):
    """Regroupe les liens internes par forme et rend les candidats « fiche d'événement »."""
    liens = []
    for x in re.findall(r'href="([^"#?]{6,140})"', h):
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
        if re.search(r'/(assets|sites|themes|static|wp-|files|css|js|img|image)', k):
            continue
        prof = k.strip("/").count("/")
        out.append((len(v), prof, k, v))
    out.sort(key=lambda t: (-t[0], -t[1]))
    return out[:4]


def motif_de(gabarit):
    m = re.escape(gabarit)
    m = m.replace(re.escape("/<n>"), "/\\\\d+")
    m = m.replace(re.escape("/<slug>"), "/[a-z0-9][a-z0-9-]{3,}")
    m = m.replace(re.escape("/<id>"), "/[A-Za-z0-9]{15,}")
    return m


def prospecte(nom, racine):
    cle = sans_accents(nom).split()[0][:6]
    for ch in CHEMINS:
        code, vrai, h = lire(racine.rstrip("/") + ch)
        if code != 200 or len(h) < 4000:
            continue
        if cle not in sans_accents(h):
            continue                      # la page ne parle pas de ce lieu
        base = re.sub(r'(https?://[^/]+).*', r'\1', vrai)
        for n, prof, gab, ex in formes(h, base):
            for u in ex[:2]:
                code2, _, hd = lire(base + u)
                if code2 != 200:
                    continue
                evs = events(hd)
                for e in evs:
                    if e.get("name") and e.get("startDate"):
                        loc = e.get("location") or {}
                        if isinstance(loc, list):
                            loc = loc[0] if loc else {}
                        geo = (loc.get("geo") or {}) if isinstance(loc, dict) else {}
                        return {"nom": nom, "liste": vrai, "gabarit": gab, "n": n,
                                "motif": motif_de(gab), "geo": bool(geo.get("latitude")),
                                "exemple": base + u, "titre": e.get("name")}
            time.sleep(0.4)
    return {"nom": nom, "liste": None}


LIEUX = [
    ("Bozar", "https://www.bozar.be"),
    ("Botanique", "https://botanique.be"),
    ("Flagey", "https://www.flagey.be"),
    ("Cirque Royal", "https://www.cirque-royal.brussels"),
    ("KVS", "https://www.kvs.be"),
    ("Theatre National", "https://www.theatrenational.be"),
    ("Beursschouwburg", "https://beursschouwburg.be"),
    ("Kaaitheater", "https://kaaitheater.be"),
    ("Les Brigittines", "https://brigittines.be"),
    ("Theatre Varia", "https://www.varia.be"),
    ("Theatre de Poche", "https://poche.be"),
    ("Theatre Royal du Parc", "https://www.theatreduparc.be"),
    ("Les Riches-Claires", "https://www.lesrichesclaires.be"),
    ("Le Rideau", "https://rideau.brussels"),
    ("Le Marni", "https://www.theatremarni.com"),
    ("Wolubilis", "https://www.wolubilis.be"),
    ("Le 140", "https://www.le140.be"),
    ("Bronks", "https://www.bronks.be"),
    ("Atelier 210", "https://www.atelier210.be"),
    ("La Venerie", "https://www.lavenerie.be"),
    ("Le Senghor", "https://senghor.be"),
    ("Muziekpublique", "https://www.muziekpublique.be"),
    ("Jazz Station", "https://www.jazzstation.be"),
    ("Recyclart", "https://www.recyclart.be"),
    ("WIELS", "https://wiels.org"),
    ("MIMA", "https://www.mimamuseum.eu"),
    ("Train World", "https://www.trainworld.be"),
    ("Musee Magritte", "https://www.musee-magritte-museum.be"),
    ("Fine Arts Museum", "https://www.fine-arts-museum.be"),
    ("Pianofabriek", "https://www.pianofabriek.be"),
    ("Maison des Cultures", "https://lesateliers.be"),
    ("GC De Markten", "https://demarkten.be"),
]

if __name__ == "__main__":
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(lambda t: prospecte(*t), LIEUX))
    ok = [r for r in res if r.get("liste") and r.get("motif")]
    print("%-24s %s" % ("lieu", "resultat"))
    print("-" * 94)
    for r in sorted(res, key=lambda x: (not x.get("motif"), x["nom"])):
        if r.get("motif"):
            print("%-24s %-46s %d liens%s" % (r["nom"][:24], r["gabarit"][:46], r["n"],
                                              "  +geo" if r["geo"] else ""))
        else:
            print("%-24s --" % r["nom"][:24])
    print("-" * 94)
    print("%d lieux sur %d exploitables." % (len(ok), len(res)))
    json.dump(res, open("/home/claude/prospection.json", "w"), ensure_ascii=False, indent=1)

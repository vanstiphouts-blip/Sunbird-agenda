#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prepare salles_js.json : trouve la page d'agenda de chaque lieu et le place sur la carte.

Les sites qui se remplissent en JavaScript rendent un HTML vide : on ne peut pas juger de
leur contenu ici. On se contente donc de retenir le premier chemin qui repond 200, et c'est
le moissonneur au navigateur qui dira s'il y a quelque chose a prendre.

Le geocodage passe par Nominatim, un appel par seconde comme leur usage le demande.

    python3 batir_salles_js.py
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
UA = ("sunbird-agenda/1.0 (agenda pour l'app Sunbird; "
      "https://github.com/vanstiphouts-blip/sunbird-agenda)")

CHEMINS = ["/fr/agenda", "/agenda", "/fr/programme", "/programme", "/fr/concerts", "/concerts",
           "/fr/evenements", "/evenements", "/fr/spectacles", "/spectacles", "/fr/calendrier",
           "/calendrier", "/nl/agenda", "/en/agenda", "/en/programme", "/en/events",
           "/activites", "/fr/activites", "/saison", "/fr/saison", "/fr", "/"]

# (nom, categorie, requete de geocodage, racine du site)
# Cinematek est absent : son robots.txt interdit /films/, on n'insiste pas.
LIEUX = [
    ("Botanique", "Concert", "Botanique, Rue Royale 236, Bruxelles", "https://botanique.be"),
    ("Cirque Royal", "Concert", "Cirque Royal, Bruxelles", "https://www.cirque-royal.brussels"),
    ("VK Concerts", "Concert", "VK, Schoolstraat 76, Molenbeek, Bruxelles", "https://www.vkconcerts.be"),
    ("Magasin 4", "Concert", "Magasin 4, Bruxelles", "https://magasin4.be"),
    ("Jazz Station", "Concert", "Jazz Station, Chaussee de Louvain 193A, Bruxelles", "https://www.jazzstation.be"),
    ("Muziekpublique", "Concert", "Muziekpublique, Place du Luxembourg, Bruxelles", "https://www.muziekpublique.be"),
    ("Pianofabriek", "Concert", "Pianofabriek, Rue du Fort 35, Saint-Gilles, Bruxelles", "https://www.pianofabriek.be"),
    ("Le Senghor", "Concert", "Le Senghor, Chaussee de Wavre 366, Etterbeek, Bruxelles", "https://senghor.be"),
    ("La Venerie", "Concert", "La Venerie, Watermael-Boitsfort, Bruxelles", "https://www.lavenerie.be"),
    ("GC De Markten", "Concert", "De Markten, Oude Graanmarkt 5, Bruxelles", "https://demarkten.be"),
    ("Theatre National", "Theatre", "Theatre National, Boulevard Emile Jacqmain 111, Bruxelles", "https://www.theatrenational.be"),
    ("Theatre Royal du Parc", "Theatre", "Theatre Royal du Parc, Rue de la Loi 3, Bruxelles", "https://www.theatreduparc.be"),
    ("Theatre Royal des Galeries", "Theatre", "Theatre Royal des Galeries, Bruxelles", "https://www.trg.be"),
    ("Les Tanneurs", "Theatre", "Theatre Les Tanneurs, Rue des Tanneurs 75, Bruxelles", "https://www.lestanneurs.be"),
    ("La Balsamine", "Theatre", "La Balsamine, Avenue Felix Marchal 1, Schaerbeek, Bruxelles", "https://balsamine.be"),
    ("Theatre de Poche", "Theatre", "Theatre de Poche, Bois de la Cambre, Bruxelles", "https://poche.be"),
    ("Theatre Marni", "Theatre", "Theatre Marni, Rue de Vergnies 25, Ixelles, Bruxelles", "https://www.theatremarni.com"),
    ("Le Rideau", "Theatre", "Rideau de Bruxelles, Bruxelles", "https://rideau.brussels"),
    ("Le 140", "Theatre", "Theatre 140, Avenue Eugene Plasky 140, Schaerbeek, Bruxelles", "https://www.le140.be"),
    ("Theatre de la Vie", "Theatre", "Theatre de la Vie, Rue Traversiere 45, Saint-Josse, Bruxelles", "https://www.theatredelavie.be"),
    ("Le Public", "Theatre", "Theatre Le Public, Rue Braemt 64, Saint-Josse, Bruxelles", "https://www.theatrelepublic.be"),
    ("Les Riches-Claires", "Theatre", "Theatre des Riches-Claires, Rue des Riches Claires 24, Bruxelles", "https://www.lesrichesclaires.be"),
    ("Les Brigittines", "Theatre", "Les Brigittines, Petite rue des Brigittines, Bruxelles", "https://brigittines.be"),
    ("Wolubilis", "Theatre", "Wolubilis, Woluwe-Saint-Lambert, Bruxelles", "https://www.wolubilis.be"),
    ("Atelier 210", "Theatre", "Atelier 210, Chaussee Saint-Pierre 210, Etterbeek, Bruxelles", "https://www.atelier210.be"),
    ("Bronks", "Theatre", "Bronks, Varkensmarkt 15, Bruxelles", "https://www.bronks.be"),
    ("Beursschouwburg", "Theatre", "Beursschouwburg, Rue Auguste Orts 20, Bruxelles", "https://beursschouwburg.be"),
    ("Espace Magh", "Theatre", "Espace Magh, Rue du Poincon 17, Bruxelles", "https://www.espacemagh.be"),
    ("WIELS", "Exposition", "WIELS, Avenue Van Volxem 354, Forest, Bruxelles", "https://wiels.org"),
    ("MIMA", "Exposition", "MIMA Museum, Quai du Hainaut 41, Molenbeek, Bruxelles", "https://www.mimamuseum.eu"),
    ("Train World", "Exposition", "Train World, Place Princesse Elisabeth 5, Schaerbeek, Bruxelles", "https://www.trainworld.be"),
    ("CIVA", "Exposition", "CIVA, Rue de l'Ermitage 55, Ixelles, Bruxelles", "https://civa.brussels"),
    ("Villa Empain", "Exposition", "Villa Empain, Avenue Franklin Roosevelt 67, Bruxelles", "https://www.villaempain.com"),
    ("Musees royaux des Beaux-Arts", "Exposition", "Musees royaux des Beaux-Arts, Rue de la Regence 3, Bruxelles", "https://www.fine-arts-museum.be"),
]


def ouvre(u, delai=25):
    r = urllib.request.Request(u, headers={"User-Agent": UA})
    with urllib.request.urlopen(r, timeout=delai) as f:
        return f.getcode(), f.geturl()


def chemin_agenda(racine):
    for c in CHEMINS:
        for hote in (racine, racine.replace("://www.", "://") if "://www." in racine
                     else racine.replace("://", "://www.")):
            try:
                code, final = ouvre(hote + c)
                if code == 200:
                    return final
            except Exception:
                continue
    return None


def geocode(q):
    u = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "json", "limit": 1, "countrycodes": "be"})
    r = urllib.request.Request(u, headers={"User-Agent": UA})
    with urllib.request.urlopen(r, timeout=30) as f:
        d = json.loads(f.read())
    return (float(d[0]["lat"]), float(d[0]["lon"])) if d else None


def main():
    out, manques = [], []
    for nom, cat, adr, racine in LIEUX:
        url = chemin_agenda(racine)
        if not url:
            manques.append((nom, "aucune page d'agenda n'a repondu"))
            print("  --   %-28s aucune page" % nom, flush=True)
            continue
        try:
            g = geocode(adr)
        except Exception:
            g = None
        time.sleep(1.2)
        if not g:
            manques.append((nom, "non geocode"))
            print("  --   %-28s non geocode" % nom, flush=True)
            continue
        out.append({"nom": nom, "categorie": cat, "url": url,
                    "lat": round(g[0], 6), "lon": round(g[1], 6)})
        print("  ok   %-28s %s" % (nom, url[:60]), flush=True)
    json.dump(out, open(os.path.join(ICI, "salles_js.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("\n%d lieu(x) prets, %d ecarte(s)" % (len(out), len(manques)))
    for n, p in manques:
        print("   %-28s %s" % (n, p))


if __name__ == "__main__":
    main()

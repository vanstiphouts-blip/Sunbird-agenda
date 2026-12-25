#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L'épreuve du relevé : huit fiches inventées, bâties comme celles d'une vraie salle, passées dans tout le lecteur, sans réseau.

`tarifs.py` lit bien une liste de prix, mais ce que `recolte.py` lui donnait avait perdu ses étiquettes : les mots que chaque page répète
(« Tickets », « Étudiant ») étaient ôtés avant lui. Un concert à quarante euros est resté affiché « dès 8 € » une nuit de plus. D'où cette épreuve,
qui juge la sortie et non une étape. Elle doit dire « 0 faux » avant que le relevé de nuit ne parte.

    python3 epreuve.py
"""
import datetime as dt

import recolte as R

TETE = ["Offrez un repas de nouvel an à une personne sans abri pour 5 €", "Rechercher", "Agenda", "Infos visiteurs", "Chèque-cadeau 25 €"]
PIED = ["Frais de résa compris", "Grande salle - Debout", "Portes", "19:00", "Ajouter au calendrier", "Mobilité", "Nos concerts finissent à 22h30."]


def fiche(k, titre, jour, prix, auj, tete=TETE, pied=PIED):
    L = tete + ["%s 20:00" % jour.strftime("%d.%m.%Y"), titre, "Concert", "Le numéro %d revient avec un disque enregistré l'an dernier." % k] + prix + pied
    return {"u": "https://essai.invalid/agenda/%s" % titre.lower().replace(" ", "-"), "og": titre, "ti": titre, "ld": [[titre, jour.strftime("%Y-%m-%dT20:00:00+01:00"), jour.strftime("%Y-%m-%dT22:30:00+01:00"), ""]],
            "h1": [titre], "tx": "\n".join(L), "lu": auj.isoformat(), "v": 3, "frais": 9}


def passe(nom, fiches, attendu, auj, **plus):
    C = {f["u"]: f for f in fiches}; page = "<html><body>" + "".join('<p><a href="%s">x</a></p>' % u for u in C) + "</body></html>"
    R.lire = lambda u: (200, u, page)
    conf = dict({"nom": "Salle d'essai", "cat": "Concert", "lat": 50.8468, "lon": 4.3525, "listes": ["https://essai.invalid/agenda"], "motif": "/agenda/[a-z0-9-]+"}, **plus)
    E, _ = R.recolte(conf, auj, C); lu = {e["n"]: e.get("p") for e in E}; faux = 0
    for f, p in zip(fiches, attendu):
        if lu.get(f["ti"], "absent") != p: faux += 1; print("FAUX", nom, "|", f["ti"], "| attendu", p, "| lu", lu.get(f["ti"], "absent"))
    return len(fiches), faux


def main():
    auj = dt.date.today(); j = lambda k: auj + dt.timedelta(days=6 + 3 * k); N = ["Ardoise", "Brume", "Cobalt", "Dune", "Erable", "Falaise", "Granit", "Houle"]; n = f = 0
    # le tarif social est le cinquième du plein tarif, et tous les mots se répètent d'une page à l'autre
    P = [17, 20, 40, 43, 10, 65, 38, 29]
    ab = [fiche(k, N[k], j(k), ["Tickets", "Étudiant", "€ %g" % round(P[k] * .8, 1), "Paspartoe/UiTPAS (tarif social)", "€ %g" % (P[k] / 5), "Article 27", "€ 1.25", "Tickets", "€ %d" % P[k]], auj) for k in range(8)]
    a, b = passe("plein tarif", ab, P, auj); n += a; f += b
    # membres et non-membres
    mv = [fiche(k, N[k], j(k), ["Tarif membres", "€ %d" % (P[k] - 2), "Tarif non-membres", "€ %d" % P[k]], auj) for k in range(8)]
    a, b = passe("non-membres", mv, P, auj); n += a; f += b
    # une échelle de prix, un nombre par ligne : on choisit son barreau
    va = [fiche(k, N[k], j(k), ["Tarifs", "Pay what you can", "10 / 13 /", "17", "/ 22 / 27 €"], auj) for k in range(8)]
    a, b = passe("prix au choix", va, [10] * 8, auj); n += a; f += b
    # rien sur la page : ni les cinq euros du repas offert, ni le chèque-cadeau
    a, b = passe("sans prix", [fiche(k, N[k], j(k), [], auj) for k in range(8)], [None] * 8, auj); n += a; f += b
    a, b = passe("gratuit", [fiche(k, N[k], j(k), ["Entrée libre"] if k % 2 else ["Prix : %d €" % P[k]], auj) for k in range(8)], [0 if k % 2 else P[k] for k in range(8)], auj); n += a; f += b
    print("%d fiches, %d faux" % (n, f)); return 1 if f else 0


if __name__ == "__main__":
    raise SystemExit(main())

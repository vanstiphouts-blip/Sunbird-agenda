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


MOISF = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
JOURSF = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()


def page(titre, lignes, auj, chemin="agenda"):
    L = TETE + [titre] + lignes + PIED[4:]
    return {"u": "https://essai.invalid/%s/%s" % (chemin, titre.lower().replace(" ", "-")), "og": titre, "ti": titre, "ld": [], "h1": [titre], "tx": "\n".join(L), "lu": auj.isoformat(), "v": 3, "frais": 9}


def passe_dates(nom, fiches, attendu, auj, **plus):
    C = {f["u"]: f for f in fiches}; html = "<html><body>" + "".join('<p><a href="%s">x</a></p>' % u for u in C) + "</body></html>"; R.lire = lambda u: (200, u, html)
    conf = dict({"nom": "Salle d'essai", "cat": "Expo", "lat": 50.8468, "lon": 4.3525, "listes": ["https://essai.invalid/agenda"], "motif": "/agenda/[a-z0-9-]+"}, **plus)
    E, _ = R.recolte(conf, auj, C); faux = 0
    for f, a in zip(fiches, attendu):
        lu = sorted((e["d"][:10], (e.get("f") or "")[:10]) for e in E if e["n"] == f["ti"])
        if lu != a: faux += 1; print("FAUX", nom, "|", f["ti"], "| attendu", a, "| lu", lu[:4])
    return len(fiches), faux


def passe_annonces(auj):
    """Ce qui vient d'être annoncé porte sa date, et rien d'autre ne bouge dans la fiche."""
    import copy, publier
    j = lambda n: (auj + dt.timedelta(days=n)).isoformat(); S = lambda n, q, d, **k: dict({"n": n, "u": "https://x.be/" + n, "c": "Concert", "d": d + "T20:00", "q": q, "vu": j(0), "s": q, "lat": 50.85, "lon": 4.35, "a": "Rue Haute 1, 1000", "p": 12}, **k)
    vieux = [S("Titre %d" % i, "Salle A", j(20 + i)) for i in range(12)]; connus = publier.annonces(copy.deepcopy(vieux), {}, {"Salle A"}, j(-1), "")
    neufs = [S("Tout neuf", "Salle A", j(30)), S("Tout neuf", "Salle A", j(31)), S("Au bout", "Salle A", j(119)), S("Première lecture", "Salle B", j(9)), S("Ouverte depuis un mois", "Salle A", j(-30), k=1, f=j(40) + "T23:59")]; ev = copy.deepcopy(vieux + neufs)
    connus = publier.annonces(ev, connus, {"Salle A"}, j(0), j(-1)); faux = []
    if [e["n"] for e in ev if "nv" in e] != ["Tout neuf", "Tout neuf"]: faux.append("nouveaux : %s" % [e["n"] for e in ev if "nv" in e])
    if [{k: x for k, x in e.items() if k != "nv"} for e in ev] != vieux + neufs: faux.append("un champ a bougé")
    L = publier.nouveautes(ev, j(0))
    if len(L) != 1 or (L[0]["n"], L[0]["s"], L[0]["j"], L[0]["m"], L[0]["d"][:10]) != ("Tout neuf", "Salle A", 2, "Bruxelles Brussel", j(30)): faux.append("nouveau.json : %s" % L)
    ev = copy.deepcopy(vieux + neufs); publier.annonces(ev, connus, {"Salle A", "Salle B"}, j(10), j(9))
    if {e.get("nv") for e in ev if e["n"] == "Tout neuf"} != {j(0)}: faux.append("la date de l'annonce a changé")
    ev = copy.deepcopy(vieux + neufs); publier.annonces(ev, connus, {"Salle A", "Salle B"}, j(30), j(29))
    if any("nv" in e for e in ev): faux.append("encore nouveau un mois après")
    for x in faux: print("FAUX  annonces :", x)
    return 5, len(faux)


def passe_partis(auj):
    """Une séance que sa salle n'annonce plus se dit ; une page non lue, un titre corrigé, une page qui change de forme ou une séance revenue, non."""
    import publier
    j = lambda n: (auj + dt.timedelta(days=n)).isoformat(); S = lambda n, q, d, h="20:00", **k: dict({"n": n, "u": "https://x.be/" + n.lower(), "c": "Concert", "d": d + "T" + h, "q": q, "s": q}, **k); faux = []
    vieux = [S("Titre %d" % i, "Salle A", j(5 + i)) for i in range(20)]; av = {"Salle A": vieux, "Salle B": [S("Muette", "Salle B", j(3))], "Salle C": [S("C %d" % i, "Salle C", j(4 + i)) for i in range(12)]}
    ev = [e for e in vieux if e["n"] not in ("Titre 3", "Titre 4", "Titre 5", "Titre 6")] + [S("Titre 4", "Salle A", j(60)), dict(S("Le titre 5, corrigé", "Salle A", j(10)), u="https://x.be/autre"), S("Titre 6", "Salle A", j(1), k=1, f=j(30) + "T23:59"), S("Autre chose", "Salle C", j(40))]
    L = publier.partis(ev, av, {"Salle A", "Salle C"}, [], j(0)); dit = [(x["n"], x["d"][:10], x.get("r")) for x in L]
    if dit != [("Titre 3", j(8), None), ("Titre 4", j(9), j(60))]: faux.append("attendu deux séances parties : %s" % dit)
    M = publier.partis(vieux, {"Salle A": ev}, {"Salle A"}, L, j(1))
    if any(x["n"] in ("Titre 3", "Titre 4") and x["d"][:10] in (j(8), j(9)) for x in M): faux.append("une séance revenue est encore dite partie : %s" % M)
    if publier.partis(ev, {"Salle A": ev}, {"Salle A"}, L, j(40)): faux.append("une date passée, ou dite depuis plus de trente jours, reste")
    if len(publier.partis(ev, {"Salle A": ev}, {"Salle A"}, L, j(2))) != 2: faux.append("le lendemain, elles ont disparu de la liste")
    for x in faux: print("FAUX  partis :", x)
    return 4, len(faux)


def passe_partielles(auj):
    """Une source lue à moitié garde ce qui n'a pas été relu, dix jours au plus ; une fiche relue fait foi, et une vraie fin de saison passe."""
    import publier
    j = lambda n: (auj + dt.timedelta(days=n)).isoformat(); S = lambda k, d, vu=-1, q="Commune": {"n": "Pièce %d" % k, "u": "https://x.be/%d" % k, "d": j(d) + "T20:00", "q": q, "s": "Flagey", "vu": j(vu)}
    vieux = [S(k, 5 + k + 7 * z) for k in range(10) for z in (0, 1)]; faux = []; va = lambda neufs, l=vieux, lues=("Commune",): publier.partielles(neufs, {"Commune": l}, set(lues), auj.isoformat())
    a, dit = va([S(k, 5 + k, 0) for k in range(3)])
    if len(a) != 14 or dit != {"Commune": 7} or any(e["u"].endswith(("/0", "/1", "/2")) for e in a): faux.append("7 fiches de 2 dates : %d, %s" % (len(a), dit))
    if va([S(k, 5 + k, 0) for k in range(8)])[0]: faux.append("deux fiches de moins sur dix : une fin de saison ordinaire")
    if va([S(0, 5, 0)], [dict(e, vu=j(-12)) for e in vieux])[0]: faux.append("gardées plus de dix jours")
    if va([S(0, 5, 0)], lues=())[0]: faux.append("une source muette suit une autre règle")
    for x in faux: print("FAUX  à moitié :", x)
    return 4, len(faux)


def passe_soiree(auj):
    """Portes, première partie, tête d'affiche : une seule séance, à l'heure où la musique commence."""
    V = []; att = []
    for k, n in enumerate(["Ardoise", "Brume", "Cobalt", "Dune", "Erable", "Falaise", "Granit", "Houle"]):
        d = auj + dt.timedelta(days=9 + 5 * k); p = "18:30" if k % 2 else "19:30"; s = "19:30" if k % 2 else "20:30"
        jr, bloc = [d.strftime("%A"), d.strftime("%d"), d.strftime("%B"), str(d.year)], ["Ticket", "€", "19", "Extra information", "EXPECTED TIMINGS", p + " - Doors | drinks & food", s + " - Support TBC", ("20:30" if k % 2 else "21:30") + " - " + n]
        f = page(n, [], auj); f["ti"] = f["og"] = n; f["tx"] = "\n".join(["open menu", "Concerts", "Back to overview", "Concert", n, "rap"] + jr + ["Witloof Bar", p] + bloc + ["Event on Facebook", "Un disque enregistré l'an dernier, le numéro %d." % k, "When", d.strftime("%a. ") + "%d " % d.day + d.strftime("%b, %Y"), "Where", "Witloof Bar", "Doors", p, "Organiser", "Botanique", "Website"] + jr + bloc + ["Event on facebook"]); V.append(f); att.append([d.isoformat() + "T" + s])
    C = {f["u"]: f for f in V}; html = "<html><body>" + "".join('<p><a href="%s">x</a></p>' % u for u in C) + "</body></html>"; R.lire = lambda u: (200, u, html)
    E, _ = R.recolte({"nom": "Salle d'essai", "cat": "Concert", "lat": 50.8468, "lon": 4.3525, "listes": ["https://essai.invalid/agenda"], "motif": "/agenda/[a-z0-9-]+", "portes": True}, auj, C); faux = 0
    for f, a in zip(V, att):
        lu = sorted(e["d"] for e in E if e["n"] == f["ti"])
        if lu != a: faux += 1; print("FAUX  soirée |", f["ti"], "| attendu", a, "| lu", lu)
    return len(V), faux


def passe_sans_annee():
    """Une date écrite sans année, « 26/12 » : lue le 1er janvier, c'est le festival qui vient de finir, pas décembre prochain.
    Le relevé du 1er janvier 2027 avait daté du 26 au 30 décembre 2027 les cinquante-neuf séances de Noël au théâtre, finies la veille."""
    import publier as P
    n = f = 0; D = dt.date
    for (jo, mo), auj, att in [((26, 12), D(2027, 1, 1), D(2026, 12, 26)), ((30, 12), D(2027, 1, 1), D(2026, 12, 30)), ((26, 12), D(2026, 12, 20), D(2026, 12, 26)), ((5, 1), D(2026, 12, 20), D(2027, 1, 5)),
                               ((26, 12), D(2026, 10, 1), D(2026, 12, 26)), ((14, 1), D(2027, 1, 1), D(2027, 1, 14)), ((29, 2), D(2027, 1, 10), None), ((31, 4), D(2027, 1, 10), None)]:
        n += 1; vu = R.jour_mois(jo, mo, auj)
        if vu != att: f += 1; print("FAUX sans année : %02d/%02d lu le %s -> %s, attendu %s" % (jo, mo, auj, vu, att))
    auj = D(2027, 1, 1)
    # La Montagne magique : « 26/12 : 14h » lu le 1er janvier est du passé, « 06/01 : 15h » est mercredi prochain
    n += 1; ti, S_ = R.moma("Un spectacle d'essai\nTout public\n26/12 : 14h\n06/01 : 15h\n", auj)
    if S_ != [(D(2026, 12, 26), 840), (D(2027, 1, 6), 900)]: f += 1; print("FAUX sans année, séances tout public : %s" % (S_,))
    # un festival sur une page : il ne reste que la séance à venir
    html = '<html><body><a href="/programme/essai/"><div>Compagnie des Essais</div><div>Un spectacle d\'essai</div><div>Salle d\'essai</div><div>sam. 26/12 - 14:00</div><div>dim. 27/12 - 11:00</div><div>mer. 06/01 - 15:00</div></a></body></html>'
    R.lire = lambda u: (200, u, html)
    E, note = R.programme_cartes({"nom": "Festival d'essai", "cat": "Famille", "listes": ["https://essai.invalid/programme/"], "motif": "/programme/[a-z0-9-]+", "salles": {"essai": [50.8468, 4.3525, "Salle d'essai"]}}, auj, [])
    n += 1
    if [e["d"] for e in E] != ["2027-01-06T15:00"]: f += 1; print("FAUX sans année, festival sur une page : %s %s" % ([e["d"] for e in E], note))
    # le dernier filet, à la publication : une séance datée au-delà de l'horizon est retirée, une exposition ouverte depuis longtemps reste
    n += 1; ev = [{"n": "A", "d": "2027-01-06T15:00", "s": "x", "q": "x"}, {"n": "B", "d": "2027-12-26T10:00", "s": "x", "q": "Festival d'essai"}, {"n": "C", "d": "2026-03-01T10:00", "f": "2027-12-31T18:00", "k": "1", "s": "x", "q": "x"}]
    garde, loin = P.horizon(ev, "2027-01-01")
    if [e["n"] for e in garde] != ["A", "C"] or [e["n"] for e in loin] != ["B"]: f += 1; print("FAUX horizon : gardées %s, retirées %s" % ([e["n"] for e in garde], [e["n"] for e in loin]))
    n += 1; garde, loin = P.horizon(ev[:1] + ev[2:], "2027-01-01")
    if len(garde) != 2 or loin: f += 1; print("FAUX horizon : rien à retirer, et pourtant %s" % (loin,))
    print("%-28s %d cas, %d faux" % ("dates sans année", n, f)); return n, f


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
    # une rétrospective d'il y a un an, restée en ligne avec ses jours sans année : rien ; une vraie séance, avec son jour de la semaine : elle
    dit = lambda d, an=True: "%d %s%s" % (d.day, MOISF[d.month - 1], " %d" % d.year if an else ""); iso = lambda d: d.isoformat(); V = []; att = []
    for k in range(8):
        a, b = auj - dt.timedelta(days=400 - k), auj - dt.timedelta(days=370 - k); d = j(k)
        if k % 2: V.append(page("Archive " + N[k], ["Du %s au %s" % (dit(a, False), dit(b))] + ["%02d/%02d – 20h : un film" % (x.day, x.month) for x in (a, a + dt.timedelta(days=9), b)], auj)); att.append([])
        else: V.append(page(N[k], ["%s %s" % (JOURSF[d.weekday()], dit(d, False)), "20:00"], auj)); att.append([(iso(d), "")])
    a, b = passe_dates("archives", V, att, auj, cat="Cinéma"); n += a; f += b
    # une exposition ouverte tous les jours, bien au-delà de ce que le relevé regarde : sa fin est celle que la page dit
    V, att = [], []
    for k in range(8):
        a, b = auj + dt.timedelta(days=60 + 5 * k), auj + dt.timedelta(days=200 + 11 * k); L = [a + dt.timedelta(days=x) for x in range(0, 95)]
        V.append(page("Expo " + N[k], ["%d %s." % (a.day, "janv févr mars avr mai juin juil août sept oct nov déc".split()[a.month - 1]), "→", "%d %s'%02d" % (b.day, MOISF[b.month - 1], b.year % 100)] + ["%s %s, 10:00 → 18:00" % (JOURSF[x.weekday()], dit(x, False)) for x in L if x.weekday() != 0], auj)); att.append([(iso(a), iso(b))])
    a, b = passe_dates("fin au-delà de l'horizon", V, att, auj); n += a; f += b
    a, b = passe_annonces(auj); n += a; f += b
    a, b = passe_partielles(auj); n += a; f += b
    a, b = passe_partis(auj); n += a; f += b
    a, b = passe_soiree(auj); n += a; f += b
    a, b = passe_sans_annee(); n += a; f += b
    print("%d fiches, %d faux" % (n, f)); return 1 if f else 0


if __name__ == "__main__":
    raise SystemExit(main())

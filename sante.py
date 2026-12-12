#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Veille sur le relevé : repère les salles qui se taisent.

Le relevé tourne seul chaque matin. Son garde-fou ne voit que l'effondrement global :
une salle qui tombe à zéro pendant que les autres compensent passe inaperçue, et son
absence ressemble à une morte-saison. Ce programme compare chaque salle à sa propre
habitude sur les derniers relevés et dit laquelle sort du lot.

    python3 sante.py                 # rapport en clair
    python3 sante.py --markdown      # pour le corps d'un ticket

Sort 0 si tout va bien, 1 s'il y a matière à regarder.
"""

import argparse
import json
import os
import statistics
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
FENETRE = 10          # relevés examinés
SEUIL_CHUTE = 0.4     # en dessous de 40 % de sa médiane, une salle a un souci
MINI = 4              # une salle qui n'a jamais eu plus de 3 entrées ne déclenche rien


def releves(n):
    """Rend [(jour, {salle: compte})], du plus ancien au plus récent."""
    out = []
    log = subprocess.run(["git", "log", "--format=%H %s", "-n", str(n * 3), "--", "agenda.json"],
                         cwd=ICI, capture_output=True, text=True).stdout.splitlines()
    for ligne in log:
        if " " not in ligne:
            continue
        h, sujet = ligne.split(" ", 1)
        txt = subprocess.run(["git", "show", "%s:agenda.json" % h],
                             cwd=ICI, capture_output=True, text=True).stdout
        try:
            d = json.loads(txt)
        except Exception:
            continue
        jour = (d.get("genere") or sujet)[:10]
        out.append((jour, {b["salle"]: b["n"] for b in d.get("salles", [])}))
        if len(out) >= n:
            break
    return out[::-1]


def analyse():
    r = releves(FENETRE)
    if len(r) < 3:
        return [], r, "pas assez de relevés pour juger (%d)" % len(r)
    salles = sorted({s for _, m in r for s in m})
    alertes = []
    for s in salles:
        serie = [m.get(s) for _, m in r if s in m]
        if len(serie) < 3:
            alertes.append((s, "apparue récemment", serie))
            continue
        passe, maintenant = serie[:-1], serie[-1]
        med = statistics.median(passe)
        if med < MINI:
            continue                      # trop petite pour qu'une variation veuille dire quoi que ce soit
        if maintenant == 0:
            alertes.append((s, "muette (médiane %d)" % med, serie))
        elif maintenant < med * SEUIL_CHUTE:
            alertes.append((s, "%d contre une médiane de %d" % (maintenant, med), serie))
    manquantes = [s for s in r[0][1] if s not in r[-1][1]]
    for s in manquantes:
        alertes.append((s, "disparue du relevé", [r[0][1][s]]))
    return alertes, r, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--markdown", action="store_true")
    a = ap.parse_args()
    alertes, r, souci = analyse()

    if a.markdown:
        if souci:
            print("Veille du relevé : %s." % souci)
            return 0
        jours = [j for j, _ in r]
        print("## Veille du relevé — %s" % jours[-1])
        print()
        if not alertes:
            print("Rien à signaler. %d salles suivies sur %d relevés (%s au %s)."
                  % (len(r[-1][1]), len(r), jours[0], jours[-1]))
        else:
            print("%d salle(s) sortent de leur habitude sur les %d derniers relevés :"
                  % (len(alertes), len(r)))
            print()
            print("| Salle | Constat | Série |")
            print("|---|---|---|")
            for s, quoi, serie in alertes:
                print("| %s | %s | %s |" % (s, quoi, " → ".join(str(x) for x in serie)))
            print()
            print("Une salle muette vient d'un site qui a changé de forme, ou d'une vraie "
                  "morte-saison. Pour trancher : onglet Actions → **Analyser un lieu**, avec "
                  "l'adresse de la salle.")
        print()
        print("| Salle | %s |" % " | ".join(j[5:] for j, _ in r))
        print("|---|%s" % ("---|" * len(r)))
        for s in sorted(r[-1][1]):
            print("| %s | %s |" % (s, " | ".join(str(m.get(s, "—")) for _, m in r)))
        return 1 if alertes else 0

    if souci:
        print(souci)
        return 0
    print("%d relevés, du %s au %s" % (len(r), r[0][0], r[-1][0]))
    for s in sorted(r[-1][1]):
        serie = [m.get(s, "—") for _, m in r]
        print("  %-24s %s" % (s[:24], " ".join(str(x).rjust(4) for x in serie)))
    print("-" * 60)
    if not alertes:
        print("Rien à signaler.")
    else:
        for s, quoi, _ in alertes:
            print("  ALERTE  %-24s %s" % (s[:24], quoi))
    return 1 if alertes else 0


if __name__ == "__main__":
    sys.exit(main())

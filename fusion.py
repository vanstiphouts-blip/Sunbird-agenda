#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verse le relevé au navigateur (agenda_js.json) dans l'agenda que lit l'app.

Les deux moissonneurs ne se marchent pas dessus : l'agrégateur HTML garde ses salles,
celui-ci ajoute les siennes. Une salle presente des deux cotes verrait ses entrees
remplacees par les plus recentes, jamais doublees.

    python3 fusion.py
"""
import json
import os

ICI = os.path.dirname(os.path.abspath(__file__))


def main():
    a = json.load(open(os.path.join(ICI, "agenda.json"), encoding="utf-8"))
    js = json.load(open(os.path.join(ICI, "agenda_js.json"), encoding="utf-8"))
    salles_js = {x["lieu"] for x in js["evenements"]}

    # on retire d'abord les anciennes entrees de ces salles, puis on verse les neuves
    garde = [e for e in a["evenements"] if e.get("s") not in salles_js]
    retires = len(a["evenements"]) - len(garde)

    for e in js["evenements"]:
        garde.append({"n": e["titre"], "s": e["lieu"], "d": e["date"] + "T20:00",
                      "f": e["date"] + "T23:59", "lat": e.get("lat"), "lon": e.get("lon"),
                      "u": e.get("lien") or "", "c": e.get("categorie") or "Spectacle", "k": 1})

    garde.sort(key=lambda e: (e["d"], e.get("s") or ""))
    a["evenements"] = garde
    # « salles » est le compte rendu du relevé, une entrée par salle : on y ajoute les
    # nôtres sans écraser celles de l'agrégateur HTML.
    compte = {}
    for e in js["evenements"]:
        compte[e["lieu"]] = compte.get(e["lieu"], 0) + 1
    rendu = [x for x in (a.get("salles") or []) if x.get("salle") not in salles_js]
    for nom, n in sorted(compte.items()):
        rendu.append({"salle": nom, "n": n, "lus": n, "secondes": 0, "soucis": [],
                      "moteur": "navigateur"})
    rendu.sort(key=lambda x: x.get("salle") or "")
    a["salles"] = rendu
    json.dump(a, open(os.path.join(ICI, "agenda.json"), "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    print("versé : %d événement(s) de %s ; %d ancienne(s) entrée(s) remplacée(s)"
          % (len(js["evenements"]), ", ".join(sorted(salles_js)), retires))
    print("agenda.json : %d événement(s), %d salle(s)" % (len(garde), len(a["salles"])))


if __name__ == "__main__":
    main()

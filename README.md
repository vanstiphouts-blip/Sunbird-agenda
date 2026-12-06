# sunbird-agenda

Agrégateur des agendas culturels bruxellois pour l'application **Sunbird**.
Il produit un seul fichier, [`agenda.json`](agenda.json), que l'application télécharge
en une requête.

```
https://raw.githubusercontent.com/vanstiphouts-blip/sunbird-agenda/main/agenda.json
```

## Pourquoi

Il n'existe pas, à Bruxelles, de source ouverte et gratuite des événements culturels.
L'UiTdatabank de publiq les couvre tous, mais la production coûte 125 € par an.

Un relevé fait le 6 décembre 2026 sur treize salles — Ancienne Belgique, Bozar,
Botanique, Flagey, Cirque Royal, KVS, Théâtre National, Halles de Schaerbeek,
Beursschouwburg, La Monnaie, Forest National, Wolubilis, Le 140 — a cherché un flux
iCal, un flux RSS, et du schema.org sur les pages de liste :

> **Aucune** n'expose de flux complet. Seule la Bibliothèque royale publie un iCal.

En revanche, plusieurs salles posent un `Event` **schema.org** sur la fiche de chaque
événement : une donnée mise là exprès pour être lue par des machines. C'est ce que ce
programme rassemble.

## Ce qu'il s'interdit

- Il lit `robots.txt` et renonce à toute adresse qui y est refusée.
- Il attend une seconde entre deux requêtes vers une même salle.
- Il s'annonce avec un agent utilisateur explicite, qui porte l'adresse de ce dépôt.
- Il ne recopie ni les descriptions longues ni les images : seulement de quoi dire
  quoi, où et quand, plus le lien vers la page officielle de l'organisateur.
- Il tourne **une fois par jour, à un seul endroit**. Aucun téléphone ne visite les
  sites des salles.
- Il géocode chaque salle une seule fois ; le résultat est gardé dans `salles.json`.

Si une salle souhaite ne pas y figurer, ouvrez une *issue* : elle sera retirée.

## Salles couvertes

| Salle | Méthode |
|---|---|
| Ancienne Belgique | schema.org sur la fiche |
| La Monnaie | schema.org sur la fiche |
| Halles de Schaerbeek | schema.org sur la fiche |
| KBR | flux iCal |

La liste est dans [`salles.json`](salles.json). En ajouter une demande trois choses :
l'adresse de la page de liste, une expression régulière qui reconnaît les liens de
fiches, et le nombre de pages. Si la fiche porte du schema.org, il n'y a rien d'autre
à écrire.

**Pas encore couvertes, et pourquoi.** Bozar n'a pas de schema.org mais des dates ISO
dans la page : faisable avec une règle sur mesure. Le Botanique écrit sa liste en
JavaScript. Flagey et le Cirque Royal n'ont pas répondu au relevé. Le KVS et le
Théâtre National demandent un examen plus poussé de leurs liens.

## Le fichier produit

```json
{
  "genere": "2026-12-06T07:10:00+0100",
  "horizon_jours": 120,
  "salles": [{"salle": "Ancienne Belgique", "n": 148, "lus": 160, "soucis": []}],
  "evenements": [
    {"n": "Blondshell", "s": "Ancienne Belgique", "d": "2026-12-08T19:00",
     "f": null, "lat": 50.84725, "lon": 4.34876,
     "a": "Boulevard Anspach 110", "u": "https://…", "c": "Concert"}
  ]
}
```

Les clés sont courtes parce que le fichier est téléchargé par des téléphones.
`salles` porte le bilan de chaque salle, y compris ses pannes : une salle muette se
voit, elle ne disparaît pas en silence.

## Faire tourner à la main

```bash
python3 agregateur.py                       # écrit agenda.json
python3 agregateur.py --salle "La Monnaie"  # une seule salle, pour mettre au point
python3 agregateur.py --geo                 # compléter les coordonnées manquantes
```

Aucune dépendance : bibliothèque standard de Python 3 seulement.

## Le relevé automatique

[`.github/workflows/agenda.yml`](.github/workflows/agenda.yml) relance le programme
chaque jour à 04:17 UTC et publie le résultat. Un garde-fou refuse de remplacer un bon
fichier par un relevé manifestement cassé : moins de 20 événements, ou une chute de
plus de 60 % par rapport à la veille, et la publication est abandonnée.

## Licence

Le code : domaine public (CC0). Les données restent celles des organisateurs ; chaque
entrée renvoie à leur page officielle.

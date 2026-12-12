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
| Bozar | attributs `data-start-date` |
| La Monnaie | schema.org sur la fiche |
| KBR | flux iCal |
| Kaaitheater | schema.org sur la fiche |
| Théâtre Varia | schema.org sur la fiche |
| KVS | schema.org sur la fiche |
| Halles de Schaerbeek | schema.org sur la fiche |
| Recyclart | schema.org sur la fiche |

La liste est dans [`salles.json`](salles.json). En ajouter une demande trois choses :
l'adresse de la page de liste, une expression régulière qui reconnaît les liens de
fiches, et le nombre de pages. Si la fiche porte du schema.org, il n'y a rien d'autre
à écrire.

Trois méthodes existent : `schema` (un `Event` schema.org sur la fiche), `ical` (un
flux complet), et `attributs` (les dates dans des attributs HTML, pour les sites sans
schema.org — Bozar écrit `data-start-date` sur chaque séance, avec `is-past` pour
celles qui sont passées).

**Pas encore couvertes.** Un prospecteur a passé trente-deux lieux au crible : le
Botanique écrit sa liste en JavaScript ; Flagey et le Cirque Royal n'ont pas répondu ;
le Théâtre National, Forest National, le Beursschouwburg, WIELS et une vingtaine
d'autres n'exposent ni schema.org ni flux. `prospecteur.py`, dans le dépôt de l'app,
relance cette recherche.

**Séries repliées.** Une exposition ouverte tous les jours produirait une entrée par
jour — 77 pour un même titre chez Bozar. Toute série d'au moins quatre dates
rapprochées est repliée en une seule entrée marquée « en cours », qui porte son début
et sa fin. Deux ou trois représentations restent distinctes : ce sont de vraies dates.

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

## Ajouter un lieu sans toucher au code

Onglet **Actions** du dépôt → **Analyser un lieu** → *Run workflow*. On colle l'adresse du
site, éventuellement le nom, la catégorie et la rue, et on coche **ajouter** pour l'inscrire.

L'analyseur ne se contente pas de dire « ça a l'air lisible » : il importe l'agrégateur et
lance un vrai moissonnage avec la configuration qu'il propose. Le rapport porte donc un
nombre d'événements réellement extraits. Quatre issues :

| Verdict | Ce que ça veut dire |
|---|---|
| **moissonnable** | la configuration est écrite et l'essai a sorti des événements |
| **rien extrait** | la configuration tient mais rien n'en sort — saison finie, ou motif de liens trop large |
| **rien** | aucune fiche ne porte de données structurées ; il faudrait un analyseur écrit à la main |
| **refus** | le site répond 403 aux accès automatisés, ou son `robots.txt` l'interdit — on n'insiste pas et on ne contourne pas |

En ligne de commande, c'est le même outil :

```bash
python3 analyseur.py https://www.bozar.be
python3 analyseur.py https://exemple.be --nom "Le Lieu" --categorie Concert --ajouter
```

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

# sunbird-agenda

L'agenda culturel bruxellois de l'application **Sunbird** : un seul fichier, [`agenda.json`](agenda.json), relevé une fois par jour.

```
https://raw.githubusercontent.com/vanstiphouts-blip/sunbird-agenda/main/agenda.json
```

## Pourquoi

Il n'existe pas, à Bruxelles, de source ouverte et gratuite des événements culturels. L'UiTdatabank de publiq les couvre tous, mais son usage en production coûte 125 € par an. Presque chaque salle a pourtant une page par événement, où tout est écrit : le titre, les séances, l'heure, le prix. Ce programme lit ces pages.

## Comment

| Fichier | Rôle |
|---|---|
| [`lieux.json`](lieux.json) | les lieux : adresse, page de liste, forme des liens vers les fiches |
| [`recolte.py`](recolte.py) | liste → fiches → séances, avec heure, genre, prix, état (complet, annulé) |
| [`ou.py`](ou.py) | où l'on joue vraiment : une salle en invite une autre, une tournée passe par Huy ; la fiche le dit à côté de chaque date, sous « Lieu » ou dans une phrase |
| [`styles.py`](styles.py) | le style d'un concert, d'après l'étiquette de la salle, sinon le titre, sinon rien |
| [`dates.py`](dates.py) | lit les dates en français, néerlandais et anglais ; `python3 dates.py` lance ses essais |
| [`bmusees.py`](bmusees.py) | lit les fiches de brusselsmuseums.be : la semaine, les jours de fermeture et les séances, chacun pour ce qu'il est |
| [`musees.py`](musees.py) | les horaires de 125 musées, tels que leur association les publie → [`musees.json`](musees.json) |
| [`transports.py`](transports.py) | les horaires de la STIB, des trains et des bus régionaux (De Lijn, TEC) qui passent par Bruxelles, jusqu'à leur terminus (données ouvertes, CC BY 4.0) → [`tc.bin`](tc.bin), 250 ko pour vingt-cinq jours : assez petit pour que le téléphone cherche ses trajets sans réseau ; STIB et SNCB chaque nuit, De Lijn et TEC chaque semaine ; `--essai` vérifie. Et [`avis.json`](avis.json) : ce que la STIB annonce pour tout le réseau (grève, nuit gratuite) et les jours dont l'horaire vient de changer |
| [`adresse.py`](adresse.py) | situe une adresse sans interroger personne (points d'adresse UrbIS embarqués) |
| [`publier.py`](publier.py) | fond les doublons, tranche quand deux maisons annoncent la même séance à deux endroits, garde dix jours une salle qui se tait, refuse un relevé cassé |
| [`suite.py`](suite.py) | la page suivante d'une liste : on suit le lien que la page donne elle-même, tant qu'il mène à du neuf et que `robots.txt` le permet |
| [`presentation.py`](presentation.py) | ce que dit le texte d'une fiche sans étiquette : le style d'un concert, ou que ce n'en est pas un (un film à Bozar, une soirée avec une psychothérapeute) |
| [`ixelles.py`](ixelles.py) | l'agenda de la commune d'Ixelles : salle, adresse, séances, heures des galeries ; Flagey y publie son programme |
| [`tarifs.py`](tarifs.py) | le plus petit tarif ordinaire : ni le tarif social, ni celui des étudiants, ni un supplément ; `python3 tarifs.py` vérifie |
| [`epreuve.py`](epreuve.py) | des fiches inventées, bâties comme celles d'une vraie salle, passées dans tout le lecteur : bon prix, pas d'archive prise pour une annonce, vraie fin des expositions ; lancée avant chaque relevé |
| [`communes.py`](communes.py) | les agendas d'Anderlecht, de Saint-Josse et de Woluwe-Saint-Pierre ; ni conseils communaux, ni collectes de sang, ni cours hebdomadaires |
| [`hors_ligne.py`](hors_ligne.py) | rejoue un relevé sur les fiches déjà lues, sans toucher aux sites : pour comparer deux versions du lecteur |
| [`rendu.js`](rendu.js) | ouvre dans un navigateur les rares listes qui ne se remplissent qu'à l'affichage |
| [`analyseur.py`](analyseur.py) | dit si un nouveau site se lit, et l'inscrit (onglet **Actions → Analyser un lieu**) |
| [`sante.py`](sante.py) | chaque lundi, compare chaque salle à son habitude et ouvre un ticket si l'une décroche |
| [`etablissements.py`](etablissements.py) | chaque nuit, ce qui a changé dans les bars, cafés et restaurants depuis une version de l'app (horaires, terrasses, fermetures, ouvertures) : un socle dans [`socles/`](socles), ses changements dans [`fiches/`](fiches). Un changement n'entre qu'après trois jours sans retouche. © contributeurs OpenStreetMap, ODbL |
| [`horeca.py`](horeca.py) | la liste officielle de l'AFSCA (tout ce qui sert à boire ou à manger s'y inscrit ; données ouvertes, CC BY 4.0), relue quand elle change : les nouvelles adresses, celles qui changent d'exploitant, celles qui l'ont quittée. Aucune note d'hygiène ici : l'app la demande à l'agence quand on veut la lire |
| [`heures.py`](heures.py) | les heures que les lieux publient sur leur propre site : `liens.py` ouvre déjà chaque site une fois par mois, autant y lire les heures. Seuls les changements partent vers l'app, et jamais contre OpenStreetMap |
| [`cuisine.py`](cuisine.py) | ce qu'on mange dans un lieu et les petits plus (wifi, halal, billard…), en codes courts que l'app nomme dans trois langues |

Sept façons de lire un lieu, au choix de `lieux.json` :

- ses fiches, une page par événement : la règle (`listes`, `motif`) ;
- `api: tribe`, l'interface ouverte « The Events Calendar » de WordPress ; avec `multi: true`, une compagnie qui tourne : chaque date à son adresse, et seulement en Région ;
- `api: ical`, un flux iCal ;
- `api: jours`, un calendrier jour par jour ;
- `api: hebdo`, une règle écrite sur la page (« Concerts le samedi et le dimanche à 17 h ») ; elle ne vaut que tant que la page la dit (`exige`) ;
- `api: festival`, un grand rendez-vous dont la page donne les dates ; l'année doit y être écrite, sinon on n'annonce rien ;
- `api: cartes`, un festival qui tient sur une page : une carte par spectacle, avec sa salle, ses heures et son âge.

`python3 analyseur.py https://…` dit si un site se lit et propose la fiche ; `python3 recolte.py --lieu Botanique --voir` relève un seul lieu ; `python3 verif.py 80` tire quatre-vingts séances au hasard et relit leur page officielle.

## Les liens des bars et des restaurants

Un domaine qui expire est vite racheté, souvent par un casino en ligne. `liens.py` regarde chaque nuit une cinquantaine de sites (tous en un mois) ; un lien n'est retiré qu'après deux mauvaises réponses à deux nuits différentes, et `etablissements.py` le dit alors à l'app. `python3 liens.py n123` juge une fiche sans rien écrire.

## Ce qu'il s'interdit

- Il lit `robots.txt` et renonce à toute adresse qui y est refusée. Un refus (403) ou un défi anti-robot n'est jamais contourné : Flagey, Forest National et l'Espace Magh ne sont donc pas ici.
- Une requête par seconde au plus vers un même site, une toutes les dix secondes quand `robots.txt` le demande (`Crawl-delay`), et une fiche déjà lue n'est relue que si une date approche.
- Il s'annonce avec un agent explicite, qui porte l'adresse de ce dépôt.
- Il ne recopie ni descriptions ni images : de quoi dire quoi, où et quand, plus le lien vers la page officielle.
- Il tourne à un seul endroit. Aucun téléphone ne visite les sites des salles.

Une salle qui ne souhaite pas y figurer peut ouvrir une *issue* : elle sera retirée.

## Le format

```json
{"n": "Titre", "s": "Lieu", "d": "2027-01-23T20:00", "f": "2027-01-23T22:00", "u": "https://…",
 "c": "Concert", "p": 15, "lat": 50.84, "lon": 4.35, "a": "Rue Haute 1, 1000"}
```

`k: 1` période ouverte (exposition) de `d` à `f` ; `h: 0` heure inconnue ; `o: 1` seule l'ouverture des portes est connue ; `x: 1` complet ; `p: 0` gratuit ; `b` lieu réel quand on joue ailleurs que chez `s` ; `q` source ; `oh` jours et heures d'ouverture d'une exposition ; `g` âge minimal affiché ; `t` styles d'un concert (`cla` classique, `jaz` jazz, `roc` rock, `met` metal, `pop` pop et chanson, `ele` électro, `rap` hip-hop, `mon` musiques du monde, `sou` soul, funk et blues, `exp` expérimental).

Adresses : UrbIS (Paradigm), CC-BY 4.0.

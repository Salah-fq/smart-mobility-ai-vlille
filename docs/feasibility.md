# Audit de faisabilité

Audit effectué le **1er novembre 2026** depuis Windows 11, en heure Europe/Paris.

## Verdict synthétique

La cible principale — prévoir les départs par station et par heure — est faisable. L'API OGC
annonce **4 803 462 emprunts** et expose les identifiants de stations ainsi que les dates de départ.
La disponibilité à +1 h n'est **pas activée** : le flux GBFS testé est un instantané, et le dépôt
ne possède pas encore plusieurs semaines d'historique régulier de statuts.

## Résultats réellement observés

| Source | Résultat | Schéma / volume observé | Couverture constatée |
|---|---|---|---|
| Emprunts MEL OGC API Features | Réponse JSON réussie | `numberMatched=4 803 462`, pages avec lien `next` et `startIndex` | premier départ échantillonné le 01/04/2025 ; dernière ligne de l'ordre par défaut le 21/09/2026 |
| GBFS Ilévia 2.3 | Réponses JSON réussies | 268 lignes `station_information`, 267 lignes `station_status` | instantané au moment de l'appel, `last_updated` Unix |
| Open-Meteo Archive | Réponse JSON réussie | 24 valeurs par jour et variables température, pluie, vent | heures locales `Europe/Paris` |
| Environnement | Partiel | PowerShell 7.6.5, Git 2.53 ; Python 3.14.2 trouvé hors alias Store | compatible avec l'exigence Python 3.11+ |

Les champs réels des emprunts sont notamment `id_emprunt`, `date_heure_debut`,
`date_heure_arrivee`, `id_station_depart`, `nom_station_depart`, `id_station_arrivee` et
`nom_station_arrivee`. La pagination testée utilise `limit` (maximum applicatif fixé à 10 000)
et `startIndex`.

Une anomalie a été réellement rencontrée : une ligne va du 21 septembre au 3 octobre 2026.
Le pipeline exclut par défaut les durées négatives ou supérieures à 24 heures et les compte dans
le rapport qualité.

## Correspondance des stations

Les emprunts exposent des IDs numériques (`11`, `38`, etc.) ; GBFS expose les mêmes formes sous
forme de chaînes (`"1"`, `"2"`, etc.). Le pipeline convertit les deux en chaînes décimales puis
effectue une jointure validée. Une station d'information n'avait pas de ligne de statut lors de
l'audit (268 contre 267) : une absence de statut reste manquante et n'est pas remplacée par zéro.

## Sélection pilote

La liste n'est pas codée en dur. `scripts/build_dataset.py` retient 10 stations par défaut parmi
les IDs présents à la fois dans l'extrait d'emprunts et dans GBFS, avec coordonnées/capacité
valides, classées par heures observées puis nombre de départs. La liste réelle est écrite dans
`data/processed/pilot_stations.csv` et dans `reports/data_quality.json`. Cette règle privilégie
la couverture ; une seconde itération pourra stratifier centre/périphérie après analyse complète.

La première extraction réelle de 200 000 lignes a produit la sélection suivante :

| ID | Station | Capacité | Départs dans l'extrait |
|---:|---|---:|---:|
| 5 | Massena | 40 | 3 502 |
| 43 | Theatre Sebastopol | 32 | 3 538 |
| 68 | Nationale Rue du Port | 24 | 2 676 |
| 51 | JB Lebas | 40 | 3 784 |
| 36 | Cormontaigne | 36 | 3 362 |
| 40 | Metro Gambetta | 28 | 2 640 |
| 146 | Solferino Nationale | 19 | 2 181 |
| 8 | Place Richebe | 40 | 5 010 |
| 163 | Jeanne d'Arc | 20 | 2 602 |
| 35 | Leclerc | 28 | 2 192 |

Les libellés ci-dessus sont ceux du feed GBFS, sans correction éditoriale inventée.

## Premier parcours réel du MVP

Le 01/11/2026, 200 000 lignes contiguës ont été demandées : 199 788 ont passé le filtre de durée
et 212 ont été rejetées. Le dataset a été reconstruit le 29/12/2026 en excluant le 21/04/2025. Il
contient 5 160 heures-stations, du 01/04/2025 01:00 UTC au 23/04/2025 12:00 UTC, avec 14,36 % de
zéros. Version : `97d38a744eea50c2`.

Le test final tenu à l'écart couvre du 19/04/2025 07:00 UTC au 23/04/2025 12:00 UTC, sans le 21.
Résultats provisoires en emprunts/heure :

| Modèle | MAE | RMSE |
|---|---:|---:|
| Baseline semaine précédente | 2,799 | 3,964 |
| Random Forest calendrier | 2,841 | 3,770 |
| HistGradientBoosting calendrier | 2,638 | 3,483 |
| Random Forest enrichi | 2,486 | 3,427 |
| HistGradientBoosting enrichi | **2,411** | 3,321 |

Le gain de HistGradientBoosting enrichi sur la baseline est de 0,39 emprunt/heure (intervalle à
95 % : 0,12 à 0,72, bootstrap par blocs de 6 heures). Celui des trois autres modèles n'est pas
distinguable de zéro sur cette fenêtre.

**Correction.** La première version de ce tableau comptait le 21/04/2025 comme une journée à
demande nulle, alors que la source n'a presque aucun emprunt ce jour-là. Elle annonçait 3,332 pour
la baseline et 2,929 pour le meilleur modèle. Ces valeurs ne sont pas comparables aux nouvelles :
la fenêtre de test a aussi changé.

Ces chiffres prouvent le fonctionnement de bout en bout, pas une performance finale : l'extrait ne
couvre que 22 jours et le test 78 heures. Le mode enrichi ne doit être utilisé en prévision
réelle que si les emprunts récents requis sont effectivement disponibles.

## Hypothèses et obstacles

- L'ordre par défaut de l'API semble chronologique dans les échantillons, mais il ne constitue pas
  un contrat documenté. Les tranches téléchargées gardent donc leur `startIndex` et leur période.
- Une extraction interrompue au milieu d'une heure ne permet pas de traiter les absences comme des
  zéros. Le constructeur retire les deux heures de bord et ne complète que l'intervalle réputé contigu.
- La date de mise à jour des métadonnées data.gouv.fr et la dernière date de trajet ne coïncident
  pas nécessairement. La fraîcheur est calculée depuis les observations, pas depuis la page catalogue.
- Le dataset complet est volumineux. Les scripts exigent une limite explicite et permettent la reprise.
- La météo historique Open-Meteo est réanalysée. Les métriques qui l'utilisent sont potentiellement
  plus favorables qu'une vraie prévision météo disponible à l'époque.
- Aucun collecteur périodique GBFS n'est supposé actif. Il faut le configurer dans le Planificateur
  de tâches Windows pour rendre l'extension disponibilité éventuellement faisable.

## Décision

Poursuivre le MVP sur la demande horaire. Afficher « Prévision de vélos disponibles non activée :
historique insuffisant » tant qu'au moins plusieurs semaines de collecte régulière, avec mesure de
couverture, ne sont pas disponibles.


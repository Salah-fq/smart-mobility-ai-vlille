# Toutes les stations

Prévision des emprunts par heure pour les 267 stations de l'historique, d'avril 2025 à mi-novembre
2026 : 5,3 millions d'emprunts et 3,6 millions d'heures-stations connues. Un seul modèle apprend
pour tout le réseau.

```powershell
python scripts/build_network.py
python scripts/evaluate_network.py validation
python scripts/evaluate_network.py test
python scripts/evaluate_network.py monthly
```

## Ce que le modèle reçoit

- l'heure, le jour, la météo, la position et la capacité de la station ;
- les emprunts passés de la station : heure, jour et semaine précédents, moyennes récentes ;
- les jours fériés, la veille et le lendemain, et si le même jour de la semaine passée était férié ;
- les vacances scolaires de Lille (zone B) et la position dans l'année.

Les calendriers viennent de [calendrier.api.gouv.fr](https://calendrier.api.gouv.fr/jours-feries/) et
de [data.education.gouv.fr](https://data.education.gouv.fr/explore/dataset/fr-en-calendrier-scolaire/).
Ils sont enregistrés dans `data/reference/`.

Une station sans aucun emprunt pendant au moins sept jours est jugée fermée. Ces heures ne servent ni
à apprendre ni à noter. Une fermeture n'est donc reconnue qu'après coup.

## Choix du modèle

Trois candidats ont été comparés sur la validation seule, du 22 mai au 18 août 2026 :

| Candidat | MAE |
|---|---:|
| Même heure, semaine précédente | 1,035 |
| Moyenne des 4 dernières semaines | 0,886 |
| Sans jours fériés, vacances ni saison | 0,829 |
| Avec | 0,820 |
| Avec, et un modèle plus grand | **0,805** |

Le calendrier réduit l'erreur de 1 % : le gain existe, mais il est petit sur l'ensemble des jours.

## Test final

Le modèle retenu a été testé une seule fois, du 18 août au 15 novembre 2026, sur 538 056
heures-stations. La moyenne est de 1,60 emprunt par heure et par station.

| Prévision | MAE | RMSE |
|---|---:|---:|
| Même heure, semaine précédente | 1,178 | 2,403 |
| Moyenne des 4 dernières semaines | 1,066 | 2,127 |
| Modèle sans les emprunts récents | 0,960 | 1,789 |
| **Modèle** | **0,896** | 1,656 |

- Erreur inférieure de 24 % à la semaine précédente (intervalle à 95 % : 21 à 27 %) et de 16 % à la
  moyenne de quatre semaines (11 à 21 %), par bootstrap sur les semaines.
- Sur les dix stations pilotes et les mêmes heures, le modèle du réseau fait 2,31 contre 2,36 pour
  leur modèle dédié.
- Pour le total du réseau, environ 407 emprunts par heure, l'erreur est de 12 % contre 24 % pour la
  semaine précédente.
- La période avait déjà servi à tester les dix stations pilotes. Elle n'a pas servi à choisir ce modèle.

## Mois par mois

Le modèle est réappris sur tout le passé, puis testé sur le mois suivant. Le gain est mesuré face à la
moyenne de quatre semaines. Les réglages ont été choisis sur l'été 2026 : les mois précédents
montrent la régularité du modèle, ils ne forment pas un second test indépendant.

| Mois | Semaine préc. | Moy. 4 sem. | Modèle | Gain |
|---|---:|---:|---:|---:|
| 2025-11 | 1,14 | 0,99 | **0,87** | 13 % |
| 2025-12 | 1,03 | 0,93 | **0,74** | 20 % |
| 2026-01 | 0,88 | 0,87 | **0,71** | 18 % |
| 2026-02 | 0,94 | 0,82 | **0,75** | 9 % |
| 2026-03 | 1,14 | 0,94 | **0,87** | 8 % |
| 2026-04 | 1,14 | 1,02 | **0,87** | 15 % |
| 2026-05 | 1,14 | 0,97 | **0,85** | 13 % |
| 2026-06 | 1,10 | 0,90 | **0,85** | 6 % |
| 2026-07 | 1,05 | 0,90 | **0,80** | 11 % |
| 2026-08 | 0,88 | 0,79 | **0,71** | 10 % |
| 2026-09 | 1,24 | 1,12 | **0,97** | 14 % |
| 2026-10 | 1,25 | 1,13 | **0,90** | 20 % |

## Limites

- Il bat la moyenne de quatre semaines sur 208 stations sur 263. Il est moins bon qu'elle dans le quart
  des stations les moins utilisées, environ un emprunt toutes les dix heures.
- Le test ne contient que deux jours fériés : le bon score obtenu ces jours-là reste à confirmer.
- L'historique couvre à peine plus d'une année, donc une seule fois la plupart des saisons.
- Les emprunts sont publiés avec environ six semaines de retard. Seul le modèle sans emprunts récents
  peut servir aujourd'hui. Il a été noté avec la météo observée, pas avec une météo prévue.
- L'application Streamlit présente encore les dix stations pilotes.

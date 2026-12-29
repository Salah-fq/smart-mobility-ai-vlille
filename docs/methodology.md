# Méthodologie

## Cible

La cible est `departures_count`, nombre d'emprunts dont le départ tombe dans le couple
`station_id × heure`. L'horizon MVP est +1 heure. Ce nombre n'est ni une variation de stock ni le
nombre de vélos disponibles dans une heure.

## Construction

1. Les timestamps source sont parsés en UTC puis convertis en `Europe/Paris` pour le calendrier.
2. Les lignes sans départ exploitable, les doublons et les durées aberrantes sont signalés/filtrés.
3. Les heures de bord d'un extrait sont exclues avant de compléter les zéros.
   Un jour où le réseau entier compte moins de 10 % des emprunts d'un jour médian est jugé
   manquant : ses heures sont retirées du dataset et ne servent pas de zéros dans les lags.
4. Les variables calendrier sont cycliques et explicites.
5. Les lags t-1, t-24 et t-168 sont calculés par station. Toute moyenne glissante commence par
   `shift(1)`, ce qui empêche la cible de l'heure courante d'entrer dans ses propres variables.
6. La météo historique est jointe par heure UTC, avec une étiquette de nature.

## Deux modalités d'information

- **Calendrier/météo/station** : utilisable pour une vraie heure future sans connaître les derniers
  emprunts, sous réserve de disposer de la prévision météo.
- **Enrichie de lags** : utilisable hors ligne et seulement en production si les observations
  récentes nécessaires sont réellement connues.

La baseline utilise la même heure une semaine plus tôt (`lag_168`). Si elle manque, elle se replie
sur une moyenne station × jour × heure apprise exclusivement sur l'entraînement.

## Évaluation

Les heures uniques sont divisées sans mélange aléatoire : 70 % entraînement, 15 % validation,
15 % test final. Une heure ne peut appartenir à deux jeux. Imputation et encodage sont contenus
dans un pipeline sklearn ajusté sur l'entraînement. Les modèles comparés sont Random Forest et
HistGradientBoosting, avec `random_state=42`.

Le MAE et le RMSE sont exprimés en emprunts/heure. Les prédictions négatives sont bornées à zéro
avant métriques ; les valeurs continues sont conservées dans le rapport, l'UI montrant aussi un
arrondi lisible. Les métriques par station complètent l'indicateur global.

## Biais et limites

- Le choix de stations très actives facilite l'apprentissage mais ne représente pas tout le réseau.
- Les changements de service, pannes ou travaux peuvent provoquer des ruptures de distribution.
- La météo réanalysée n'est pas une archive parfaite des prévisions alors disponibles.
- Une extraction partielle produit une évaluation provisoire, qui doit être remplacée par une
  extraction plus longue avant les conclusions finales.
- Les jours fériés et vacances ne sont pas inclus tant qu'une source versionnée n'est pas ajoutée.

## Ce que j'ai appris

À savoir expliquer au tuteur : différence entre timestamp UTC et heure locale, idempotence d'une
ingestion, agrégation par clé/heure, fuite temporelle, baseline, MAE contre RMSE, validation
chronologique, rôle d'un pipeline sklearn et différence entre demande et stock disponible.


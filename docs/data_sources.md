# Sources de données

## Emprunts V'Lille

- Catalogue : <https://www.data.gouv.fr/datasets/ilevia-emprunts-vlille>
- Ressource découverte le 01/11/2026 :
  <https://data.lillemetropole.fr/geoserver/ogc/features/v1/collections/dsp_ilevia:emprunt/items>
- Producteurs : Ilévia et Métropole Européenne de Lille.
- Licence annoncée : Licence Ouverte / Open Licence 2.0.
- Format : OGC API Features / GeoJSON ; pagination `limit` + `startIndex`.
- Volume annoncé lors du test : 4 803 462 entités.
- Limites : fréquence catalogue non renseignée, erreurs de durée possibles, pas de géométrie sur les
  emprunts, ordre de résultats à ne pas considérer comme contrat.

Le test a confirmé les champs utilisés par le code.

**Les heures sont locales, malgré leur suffixe `Z`.** Trois indices le montrent sur l'historique
complet : aucun emprunt entre 2 h et 3 h le 29/03/2026, heure supprimée par le passage à l'heure
d'été ; une pointe du matin à 8 h en juillet comme en novembre ; un changement d'heure invisible
dans les profils horaires. Le code ignore donc le suffixe et convertit depuis `Europe/Paris`.
Jusqu'au 31/12/2026, il lisait ces heures en UTC : elles étaient décalées d'une ou deux heures
par rapport à la météo et dans l'application.

## Disponibilité V'Lille

- Catalogue : <https://www.data.gouv.fr/datasets/ilevia-vlille-disponibilite-en-temps-reel>
- Découverte : <https://media.ilevia.fr/opendata/gbfs.json>
- Feeds découverts : `station_information`, `station_status`, `system_information`, `vehicle_types`.
- Version observée : GBFS 2.3.
- Fréquence catalogue annoncée : 1 minute.
- Licence annoncée : Licence Ouverte 2.0.

`station_information` fournit `station_id`, nom, latitude, longitude et capacité.
`station_status` fournit vélos/places disponibles, états installée/location/retour et
`last_reported`. Le feed reste un instantané ; seul `scripts/collect_status.py` permet de constituer
progressivement un historique local.

## Météo

- Historique : <https://open-meteo.com/en/docs/historical-weather-api>
- Prévision : <https://open-meteo.com/en/docs>
- Coordonnées du projet : 50.6292, 3.0573 (Lille).
- Variables : `temperature_2m`, `precipitation`, `wind_speed_10m` horaires.
- Fuseau demandé : UTC, pour éviter les heures doublées aux changements d'heure.

Les réponses brutes historiques sont mises en cache avec date de récupération et étiquette
« historique réanalysé ». Une prévision courante est toujours étiquetée séparément.

## Fraîcheur et attribution

Chaque collecte garde soit `collected_at_utc`, soit la date de récupération du cache. L'application
ne qualifie un statut d'actuel que s'il a moins de cinq minutes ; sinon elle affiche « dernière
donnée connue ». Les attributions Ilévia/MEL et Open-Meteo sont visibles dans l'application.


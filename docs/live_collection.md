# Collecte en direct

Le workflow [`collect.yml`](../.github/workflows/collect.yml) relève les vélos et les places
disponibles de toutes les stations, à une cadence visée de dix minutes. GitHub ne garantit pas les horaires :
des relevés peuvent arriver en retard ou manquer. Les trous seront mesurés avant tout entraînement,
jamais comblés en silence.

Les relevés sont enregistrés dans la branche `live-data`, un fichier `status/AAAA-MM-JJ.csv` par
jour UTC et une ligne par relevé :

```text
2026-12-31T09:32:47Z,2:6:25:1 3:4:14:1 …
instant UTC         ,station:vélos:places:ouverte
```

Une réponse qui contient moins de 200 stations est refusée. `smart_mobility.live.parse_line` relit
une ligne.

Source : flux GBFS d'Ilévia / Métropole Européenne de Lille, Licence Ouverte 2.0.

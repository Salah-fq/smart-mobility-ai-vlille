# Collecte en direct

Le workflow [`collect.yml`](../.github/workflows/collect.yml) relève les vélos et les places
disponibles de toutes les stations toutes les dix minutes.

Le planning de GitHub ne suffit pas : réglé sur dix minutes, il n'a lancé qu'un relevé toutes les 4 à
11 heures entre le 31/12/2026 et le 02/01/2027. Chaque lancement dure donc cinq heures, envoie chaque
relevé dès qu'il est pris, puis lance le suivant. Le planning horaire ne sert plus qu'à relancer la
chaîne après une panne. Un lancement en échec ne se relance pas lui-même.

Des relevés peuvent encore manquer. Les trous seront mesurés avant tout entraînement, jamais comblés
en silence. Pour tout arrêter : onglet *Actions*, *Collect bike availability*, *Disable workflow*,
puis annuler le lancement en cours.

Les relevés sont enregistrés dans la branche `live-data`, un fichier `status/AAAA-MM-JJ.csv` par
jour UTC et une ligne par relevé :

```text
2026-12-31T09:32:47Z,2:6:25:1 3:4:14:1 …
instant UTC         ,station:vélos:places:ouverte
```

Une réponse qui contient moins de 200 stations est refusée. `smart_mobility.live.parse_line` relit
une ligne.

Source : flux GBFS d'Ilévia / Métropole Européenne de Lille, Licence Ouverte 2.0.

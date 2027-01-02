# Prévision à une heure

Question posée toutes les dix minutes, pour chaque station ouverte : sera-t-elle **vide** (aucun vélo)
ou **pleine** (aucune place) dans 60 minutes ?

Ces règles sont écrites le 2 janvier 2027, avant tout entraînement et avant d'avoir assez de relevés
pour voir un résultat.

## Données

- Un exemple associe l'état à l'instant *t* à l'état observé à *t* + 60 min, sur des créneaux de dix
  minutes.
- Si l'un des deux relevés manque, ou si la station est fermée à l'un des deux, il n'y a pas d'exemple.
- Les variables n'utilisent que ce qui est connu à l'instant *t*. Un test automatisé le vérifie.
- Une station vide entre deux relevés n'est pas vue : on prévoit un état, pas chaque minute de l'heure.

## Références à battre

1. **Rien ne change** : une station vide le reste, les autres ne le deviennent pas.
2. **Fréquence passée** : pour le même nombre de vélos restants, part des stations devenues vides une
   heure après. Le même calcul sert pour les places.

## Règles du test

- Pas d'entraînement avant 21 jours utilisables. Un jour utilisable représente 144 créneaux pour
  lesquels le relevé existe aussi une heure plus tard.
- Découpage dans l'ordre du temps : 60 % pour apprendre, 20 % pour choisir, 20 % pour le test final,
  lancé une seule fois. Une heure est laissée vide entre deux parties.
- Mesure principale : score de Brier, calculé séparément pour « vide » et « pleine ». C'est l'écart
  quadratique moyen entre la probabilité annoncée et ce qui arrive ; plus il est bas, mieux c'est.
- Mesure complémentaire : le même score sur les seules stations qui ne sont pas encore vides ou pleines.
  Ce sont les cas où une alerte est utile.
- L'incertitude est estimée en rééchantillonnant des jours entiers.
- Le modèle est publié seulement s'il bat les **deux** références sur le test final. Sinon, le résultat
  est écrit tel quel et la meilleure référence est publiée.

## Choix fixés avant l'entraînement

Précisions ajoutées le 2 janvier 2027, avec deux heures de relevés et aucun score du modèle sur de vraies
données. Elles ne changent pas les règles ci-dessus.

- Trois candidats, des gradient boosting de scikit-learn, sont comparés sur la validation seule :
  `state` (vélos, places, variations récentes, heure et type de jour), `full` (en plus, l'état à la même
  heure la veille et la position) et `full_large` (les mêmes données, un modèle plus grand).
- « Vide » et « pleine » sont deux questions séparées : chacune a son candidat et sa décision.
- Battre une référence veut dire un score de Brier plus bas sur toutes les stations du test. Si
  l'intervalle à 95 % de l'écart contient zéro, le résultat est présenté comme non concluant.
- Pour le test final, le modèle et la fréquence passée apprennent sur les mêmes relevés, validation
  comprise.
- Les dates sont figées au moment de la validation. Les relevés arrivés ensuite n'entrent pas dans le
  test.
- Avec 21 jours, le test final ne dure qu'un peu plus de quatre jours. C'est court : le résultat sera dit
  provisoire, puis suivi en public sur les jours suivants.

```powershell
python scripts/train_live.py validation
python scripts/train_live.py test
```

La première commande refuse de démarrer avant 21 jours utilisables. Chacune ne s'exécute qu'une fois.

Répétition sur des relevés simulés, dans des dossiers séparés :

```powershell
python scripts/simulate_live.py --output ../simulation/data
python scripts/train_live.py validation --snapshots ../simulation/data --reports ../simulation/reports
python scripts/train_live.py test --snapshots ../simulation/data --reports ../simulation/reports
```

Les scores simulés vérifient le code. Ils ne disent rien de la qualité sur le vrai réseau.

## Suivre la collecte

```powershell
python scripts/fetch_live.py
python scripts/live_report.py
```

## Tableau de score

`scripts/score_live.py` note les deux références sur tous les relevés reçus et écrit
`site/scores.json`, lu par la page `site/scores.html`.

- Chaque jour UTC est noté séparément. Pour ce jour, la fréquence passée n'apprend que sur des
  résultats connus avant minuit, et seulement après un premier jour complet.
- Dès qu'elle existe, les deux méthodes sont comparées sur les mêmes jours.
- L'intervalle à 95 % rééchantillonne des jours entiers, à partir de sept jours notés.
- Les références sont recalculées après coup. Un futur modèle devra, lui, enregistrer ses prévisions
  avant de connaître le résultat.
- Voir ces scores ne change pas les règles ci-dessus : les deux références sont déjà fixées, et aucun
  score du modèle n'est montré avant son test final.

```powershell
python scripts/fetch_live.py
python scripts/score_live.py
python -m http.server 8123 --bind 127.0.0.1 --directory site
```

Puis ouvrir <http://localhost:8123/scores.html>. La
[page en ligne](https://salah-fq.github.io/smart-mobility-ai-vlille/scores.html) est recalculée à la fin de
chaque lancement de la collecte, environ toutes les cinq heures. Tout l'historique est relu à chaque
fois : ce sera à revoir après plusieurs mois de relevés.

## Carte en ligne

<https://salah-fq.github.io/smart-mobility-ai-vlille/>

La page, dans `site/`, lit directement les relevés de la branche `live-data`. Elle se met à jour toutes
les cinq minutes et signale un relevé vieux de plus de 30 minutes. Elle montre l'état réel, **pas encore
une prévision**. `scripts/build_stations.py` met à jour le nom et la position des stations.

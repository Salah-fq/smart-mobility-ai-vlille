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

## Suivre la collecte

```powershell
python scripts/fetch_live.py
python scripts/live_report.py
```

## Carte en ligne

<https://salah-fq.github.io/smart-mobility-ai-vlille/>

La page, dans `site/`, lit directement les relevés de la branche `live-data`. Elle se met à jour toutes
les cinq minutes et signale un relevé vieux de plus de 30 minutes. Elle montre l'état réel, **pas encore
une prévision**. `scripts/build_stations.py` met à jour le nom et la position des stations.

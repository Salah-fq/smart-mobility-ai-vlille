# Smart Mobility AI — V'Lille

Prototype académique qui prévoit le **nombre d'emprunts commençant par station et par heure** sur
8 à 12 stations pilotes V'Lille. Il compare une baseline hebdomadaire, une Random Forest et un
HistGradientBoosting avec un test chronologique, puis présente les données et les limites dans une
application Streamlit en français.

> Ce projet ne prédit pas encore le nombre de vélos disponibles à +1 h. La disponibilité actuelle
> est un instantané GBFS distinct ; l'extension restera désactivée tant qu'un historique local long
> et fiable ne sera pas constitué.

## Démarrage en 5 minutes sous Windows

Depuis PowerShell, à la racine du dépôt :

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest -q
streamlit run app/streamlit_app.py
```

Si l'activation PowerShell est bloquée, ne modifiez pas la politique globale. Appelez directement
l'interpréteur :

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

Python 3.11 ou supérieur est requis.

## Pipeline reproductible

Les commandes suivantes font de vrais appels réseau et peuvent prendre du temps. Les limites sont
explicites pour éviter un téléchargement accidentel des 4,8 millions de lignes.

```powershell
python scripts/check_sources.py
python scripts/fetch_trips.py --max-records 200000 --page-size 5000
python scripts/collect_status.py
python scripts/build_dataset.py
python scripts/train_models.py
python scripts/predict_example.py
streamlit run app/streamlit_app.py
```

Pour reprendre une extraction, utilisez `--start-index`. SQLite applique un upsert sur `trip_id`,
donc une tranche relancée ne crée pas de doublons :

```powershell
python scripts/fetch_trips.py --start-index 200000 --max-records 200000
```

Les fichiers `reports/metrics.json` et `models/*.joblib` ne sont créés qu'après un entraînement
réel. Ils sont ignorés par Git. N'utilisez jamais un Joblib reçu d'une source non fiable.

### Premier résultat reproductible, provisoire

Une première exécution sur 200 000 emprunts réels (1er au 23 avril 2025) a retenu 199 788 lignes
valides. Le 21 avril, quasi absent de la source, est exclu : il reste 5 160 heures-stations. Sur le
test final (19, 20, 22 et 23 avril), la baseline obtient un MAE de 2,80 emprunts/heure et
HistGradientBoosting enrichi 2,41, soit 14 % d'erreur en moins. Cette fenêtre est trop courte pour
une conclusion définitive ; les détails et toutes les variantes figurent dans
[`docs/feasibility.md`](docs/feasibility.md).

### En direct, en préparation

Les vélos et les places de toutes les stations sont relevés toutes les dix minutes
([`docs/live_collection.md`](docs/live_collection.md)). La
[carte en ligne](https://salah-fq.github.io/smart-mobility-ai-vlille/) montre leur état réel, pas encore
une prévision.

## Sources et provenance

- Emprunts historiques : [data.gouv.fr — Emprunts V'Lille](https://www.data.gouv.fr/datasets/ilevia-emprunts-vlille), ressource OGC API Features MEL.
- Disponibilité : [data.gouv.fr — disponibilité V'Lille](https://www.data.gouv.fr/datasets/ilevia-vlille-disponibilite-en-temps-reel), découverte GBFS 2.3 Ilévia.
- Météo historique et future : [Open-Meteo](https://open-meteo.com/en/docs).

Ilévia/Métropole Européenne de Lille annoncent la Licence Ouverte 2.0. Consultez
[`docs/data_sources.md`](docs/data_sources.md) pour les URL découvertes, schémas testés, dates et
limitations. Le dépôt ne contient aucune donnée personnelle et n'utilise aucun trajet individuel
au-delà des champs nécessaires à l'agrégation.

## Ce que produit chaque étape

```text
OGC emprunts -> SQLite -> contrôle qualité -> départs station × heure --┐
GBFS -> stations + instantanés ----------------------------------------┤
Open-Meteo -> météo horaire -------------------------------------------┤
                                                                      v
                           Parquet supervisé -> modèles -> Streamlit
```

- `scripts/check_sources.py` : preuve légère de disponibilité et schémas.
- `scripts/fetch_trips.py` : ingestion paginée, reprenable et dédupliquée.
- `scripts/collect_status.py` : un instantané réel GBFS, jamais un faux historique.
- `scripts/build_dataset.py` : 10 pilotes configurables, agrégats, météo et rapport qualité.
- `scripts/train_models.py` : split 70/15/15 temporel, MAE/RMSE global et par station.
- `app/streamlit_app.py` : carte, exploration, prévision et évaluation avec états vides propres.

## Choisir les stations

Le nombre se règle entre 8 et 12 :

```powershell
python scripts/build_dataset.py --pilot-count 10
```

La sélection garde les stations présentes dans les emprunts et GBFS avec coordonnées/capacité
valides, puis privilégie la couverture et l'activité. Le résultat réel est enregistré dans
`data/processed/pilot_stations.csv` ; aucune liste imaginaire n'est codée en dur.

## Collecter la disponibilité dans le temps

Une exécution manuelle :

```powershell
python scripts/collect_status.py
```

Pour une collecte toutes les 15 minutes, créez une tâche dans le **Planificateur de tâches
Windows** qui lance le chemin absolu de `.venv\Scripts\python.exe` avec l'argument chemin absolu de
`scripts\collect_status.py` et la racine du dépôt comme dossier de démarrage. Le dépôt ne prétend
pas qu'une telle tâche est active. Contrôlez les conditions d'usage et mesurez les trous avant de
modéliser la disponibilité.

## Évaluation et absence de fuite

Les moyennes glissantes sont calculées après `shift(1)`. Les heures du train, de la validation et
du test ne se chevauchent pas. Imputation et encodage sont ajustés dans les pipelines sur le train.
Deux modes sont conservés :

1. calendrier + météo + station, utilisable sans flux récent d'emprunts ;
2. enrichi de lags, seulement si les observations passées requises sont réellement connues.

Le MAE est en **emprunts par heure**. Aucune « accuracy » artificielle n'est calculée. La météo
historique est réanalysée, ce qui ne reproduit pas exactement les prévisions disponibles à l'époque.

## Qualité, tests et contribution

```powershell
pytest -q
ruff check .
ruff format --check .
```

Les tests utilisent uniquement des fixtures simulées, clairement séparées des résultats réels.
Ils couvrent les parseurs, dates/fuseaux, déduplication, agrégation, lags, split chronologique,
SQLite et un petit parcours entraînement-prédiction.

## Documentation

- [Audit de faisabilité](docs/feasibility.md)
- [Sources](docs/data_sources.md)
- [Méthodologie](docs/methodology.md)
- [Architecture](docs/architecture.md)
- [Limites](docs/limits.md)
- [Feuille de route 120 h](docs/roadmap.md)

Prototype non affilié à Ilévia ou à la MEL, sans garantie de précision ou de disponibilité.

## Auteur et licence

Salaheddine Feqqoussi, élève ingénieur à l'École Centrale de Lille. Code sous [licence MIT](LICENSE).
Les données restent soumises aux licences de leurs producteurs.

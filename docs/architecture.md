# Architecture

Le dépôt suit un flux simple :

```text
API OGC emprunts ──> normalisation/qualité ──> SQLite ──> agrégats horaires ──┐
GBFS découverte ──> stations + instantanés ──────────────────────────────────┤
Open-Meteo ───────> cache + météo horaire ──────────────────────────────────┤
                                                                              v
                                              dataset Parquet -> modèles -> Streamlit
```

`src/smart_mobility/sources` ne connaît que les API. `ingestion.py` orchestre les écritures,
`storage.py` encapsule SQLite, `features.py` construit les variables, `train.py` produit les
artefacts et `app/streamlit_app.py` ne lance jamais d'entraînement long.

Les scripts sont de minces points d'entrée et appellent le package installable. Les fichiers bruts,
la base, les modèles et les rapports générés sont ignorés par Git, à l'exception des `.gitkeep`.


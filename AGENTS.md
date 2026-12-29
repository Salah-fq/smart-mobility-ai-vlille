# Consignes de maintenance Codex

Objectif : prototype académique V'Lille qui prédit les **emprunts par heure**, sans confondre demande
et disponibilité. UI et documentation en français ; code Python typé simplement.

Priorités : provenance honnête, vraie séparation temporelle, aucune métrique inventée, mode simulé
toujours étiqueté, API avec timeout/retry et scripts Windows PowerShell.

Commandes de contrôle :

```powershell
python -m pytest -q
python -m ruff check .
python scripts/check_sources.py
python scripts/fetch_trips.py --help
python scripts/build_dataset.py --help
python scripts/train_models.py --help
streamlit run app/streamlit_app.py
```

Ne pas versionner les données brutes, SQLite, caches météo, modèles ou métriques générés. N'activer
la prévision de disponibilité à +1 h qu'après plusieurs semaines de statuts réels et une évaluation
chronologique contre la persistance.


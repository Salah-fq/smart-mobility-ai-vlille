# Architecture

![Schéma du projet : la chaîne sur l'historique et la chaîne en direct](schema.svg)

Le projet contient deux chaînes, parce que les deux sources n'ont pas le même délai : les emprunts sont
publiés avec environ six semaines de retard, l'état des stations est disponible tout de suite.

## Sur l'historique

| Étape | Code |
|---|---|
| Lire les sources | `sources/`, `history.py` |
| Contrôler et nettoyer | `quality.py`, `features.py` |
| Dix stations pilotes | `train.py`, `scripts/backtest_monthly.py`, application Streamlit |
| Toutes les stations | `calendars.py`, `network.py`, `scripts/evaluate_network.py` |

## En direct

| Étape | Code |
|---|---|
| Relever toutes les dix minutes | `live.py`, `scripts/collect_live.py`, `collect.yml` |
| Alerter si les relevés s'arrêtent | `watch.py`, `scripts/watch_collection.py`, `watch.yml` |
| Noter les méthodes simples | `availability.py`, `scoreboard.py`, `scripts/score_live.py` |
| Entraîner la prévision (à venir) | `live_model.py`, `scripts/train_live.py` |
| Publier la carte et les scores | `site/`, `pages.yml` |

Aucun serveur n'est à maintenir : GitHub Actions collecte, la branche `live-data` garde les relevés et
GitHub Pages sert des pages statiques.

## Règles

- Les modules sont dans `src/smart_mobility` ; les scripts ne sont que des points d'entrée.
- La collecte et l'alerte n'utilisent que la bibliothèque standard de Python : rien à installer, moins
  de pannes possibles.
- L'application Streamlit ne lance jamais d'entraînement.
- Les données, modèles et rapports générés ne sont pas dans Git. Seuls les calendriers publics le sont,
  dans `data/reference/`.

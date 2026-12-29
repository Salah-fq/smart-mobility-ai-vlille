"""Exemple de prédiction à partir d'un artefact local et d'une ligne du dataset."""

from __future__ import annotations

import argparse

import pandas as pd

from smart_mobility.config import settings
from smart_mobility.predict import load_local_artifact, predict_departures


def main() -> None:
    parser = argparse.ArgumentParser(description="Faire une prédiction locale reproductible.")
    parser.add_argument("--model", default="hist_gradient_boosting_calendar.joblib")
    args = parser.parse_args()
    artifact = load_local_artifact(settings.models_dir / args.model, settings.models_dir)
    rows = pd.read_parquet(settings.processed_dir / "hourly_departures.parquet")
    row = rows.sort_values("target_hour_utc").tail(1)
    prediction = predict_departures(artifact, row)[0]
    print(
        f"Station {row.iloc[0]['station_id']} — {row.iloc[0]['target_hour_local']} — "
        f"prévision: {prediction:.2f} emprunts/heure (modèle {args.model})"
    )


if __name__ == "__main__":
    main()

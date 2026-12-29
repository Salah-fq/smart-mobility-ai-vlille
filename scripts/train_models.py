"""Entraîne réellement les modèles depuis le Parquet traité."""

from __future__ import annotations

import argparse
import json

import pandas as pd

from smart_mobility.config import settings
from smart_mobility.train import TrainingConfig, train_and_evaluate


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Comparer baseline, Random Forest et HistGradientBoosting."
    )
    parser.add_argument("--trees", type=int, default=120)
    args = parser.parse_args()
    dataset_path = settings.processed_dir / "hourly_departures.parquet"
    if not dataset_path.exists():
        raise SystemExit("Dataset absent. Lancez scripts/build_dataset.py.")
    dataset = pd.read_parquet(dataset_path)
    quality_path = settings.reports_dir / "data_quality.json"
    version = json.loads(quality_path.read_text(encoding="utf-8")).get("dataset_version", "unknown")
    report = train_and_evaluate(
        dataset,
        settings.models_dir,
        settings.reports_dir / "metrics.json",
        TrainingConfig(random_forest_trees=args.trees),
        version,
    )
    summary = {
        name: {"mae": values["mae"], "rmse": values["rmse"]}
        for name, values in report["models"].items()
    }
    print(
        json.dumps(
            {"test_interval": report["intervals"], "metrics": summary}, indent=2, ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()

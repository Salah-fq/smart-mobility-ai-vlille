"""Rejoue le modèle mois par mois : appris sur tout le passé, testé sur le mois suivant.

Réglages identiques à ``train_models.py`` : rien n'est choisi à partir de ces résultats.
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from smart_mobility.config import settings
from smart_mobility.evaluate import naive_weekly_predictions, regression_metrics
from smart_mobility.train import TARGET, TrainingConfig, _available_features, _models, _preprocessor


def main() -> None:
    parser = argparse.ArgumentParser(description="Tester le modèle sur chacun des derniers mois.")
    parser.add_argument("--months", type=int, default=12)
    args = parser.parse_args()
    frame = pd.read_parquet(settings.processed_dir / "hourly_departures.parquet")
    month = frame["target_hour_local"].dt.tz_localize(None).dt.to_period("M")
    complete = [
        value
        for value in sorted(month.unique())
        if frame.loc[month == value, "target_hour_local"].max().day == value.days_in_month
    ]
    rows, predictions = [], []
    for current in complete[-args.months :]:
        train, test = frame[month < current], frame[month == current]
        result = test[["station_id", "target_hour_utc", TARGET]].copy()
        result["naive_weekly"] = naive_weekly_predictions(train, test)
        result["mean_4_weeks"] = test["mean_4_weeks"].fillna(result["naive_weekly"])
        for mode, include_lags in (("calendar", False), ("enriched", True)):
            numeric, categorical = _available_features(frame, include_lags)
            columns = [*numeric, *categorical]
            known = train.dropna(subset=["lag_168"]) if include_lags else train
            pipeline = Pipeline(
                [
                    ("preprocess", _preprocessor(numeric, categorical)),
                    ("model", _models(TrainingConfig())["hist_gradient_boosting"]),
                ]
            )
            pipeline.fit(known[columns], known[TARGET])
            result[f"hist_gradient_boosting_{mode}"] = np.clip(
                pipeline.predict(test[columns]), 0, None
            )
        names = result.columns[3:]
        rows.append(
            {
                "month": str(current),
                "n_test": len(test),
                "mean_departures": float(test[TARGET].mean()),
                "mae": {
                    name: regression_metrics(result[TARGET], result[name].to_numpy())["mae"]
                    for name in names
                },
            }
        )
        predictions.append(result)
        print(rows[-1])
    pd.concat(predictions).to_parquet(
        settings.reports_dir / "backtest_predictions.parquet", index=False
    )
    (settings.reports_dir / "backtest_monthly.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()

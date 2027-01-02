"""Entraînement reproductible de deux familles de modèles et de deux modalités."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from smart_mobility.evaluate import (
    chronological_split,
    metrics_by_station,
    naive_weekly_predictions,
    regression_metrics,
)

TARGET = "departures_count"
BASE_NUMERIC_FEATURES = [
    "hour",
    "day_of_week",
    "is_weekend",
    "month",
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "temperature_2m",
    "precipitation",
    "wind_speed_10m",
]
LAG_FEATURES = ["lag_1", "lag_24", "lag_168", "rolling_mean_24", "rolling_mean_168"]


@dataclass(frozen=True)
class TrainingConfig:
    random_state: int = 42
    random_forest_trees: int = 120
    train_fraction: float = 0.70
    validation_fraction: float = 0.15


def _available_features(frame: pd.DataFrame, include_lags: bool) -> tuple[list[str], list[str]]:
    numeric = [column for column in BASE_NUMERIC_FEATURES if column in frame.columns]
    if include_lags:
        numeric.extend(column for column in LAG_FEATURES if column in frame.columns)
    return numeric, ["station_id"]


def _preprocessor(numeric: list[str], categorical: list[str]) -> ColumnTransformer:
    numeric_pipe = Pipeline([("imputer", SimpleImputer(strategy="median"))])
    categorical_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        [("numeric", numeric_pipe, numeric), ("categorical", categorical_pipe, categorical)],
        remainder="drop",
    )


def _models(config: TrainingConfig) -> dict[str, Any]:
    return {
        "random_forest": RandomForestRegressor(
            n_estimators=config.random_forest_trees,
            min_samples_leaf=2,
            random_state=config.random_state,
            n_jobs=-1,
        ),
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            learning_rate=0.07,
            max_iter=180,
            max_leaf_nodes=31,
            l2_regularization=0.1,
            random_state=config.random_state,
        ),
    }


def train_and_evaluate(
    frame: pd.DataFrame,
    models_dir: Path,
    report_path: Path,
    config: TrainingConfig | None = None,
    dataset_version: str = "unknown",
) -> dict[str, Any]:
    """Entraîne calendrier et calendrier+lags, puis évalue une seule fois sur le test final."""

    cfg = config or TrainingConfig()
    split = chronological_split(frame, cfg.train_fraction, cfg.validation_fraction)
    models_dir.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    test_predictions = naive_weekly_predictions(split.train, split.test)
    report: dict[str, Any] = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_version": dataset_version,
        "sklearn_version": sklearn.__version__,
        "config": asdict(cfg),
        "intervals": {
            "train_start": split.train["target_hour_utc"].min().isoformat(),
            "train_end": split.train["target_hour_utc"].max().isoformat(),
            "validation_start": split.validation["target_hour_utc"].min().isoformat(),
            "validation_end": split.validation["target_hour_utc"].max().isoformat(),
            "test_start": split.test["target_hour_utc"].min().isoformat(),
            "test_end": split.test["target_hour_utc"].max().isoformat(),
        },
        "models": {
            "naive_weekly": {
                **regression_metrics(split.test[TARGET], test_predictions),
                "mode": "lags avec repli moyenne historique entraînement",
                "by_station": metrics_by_station(
                    split.test["station_id"], split.test[TARGET], test_predictions
                ),
            }
        },
    }
    prediction_rows = split.test[["station_id", "target_hour_utc", TARGET]].copy()
    prediction_rows["naive_weekly"] = np.clip(test_predictions, 0, None)
    report["models"]["naive_weekly"]["validation"] = regression_metrics(
        split.validation[TARGET], naive_weekly_predictions(split.train, split.validation)
    )
    if "mean_4_weeks" in frame.columns:
        four_weeks = split.test["mean_4_weeks"].fillna(prediction_rows["naive_weekly"])
        prediction_rows["mean_4_weeks"] = four_weeks
        report["models"]["mean_4_weeks"] = {
            **regression_metrics(split.test[TARGET], four_weeks.to_numpy()),
            "mode": "moyenne de la même heure sur les quatre dernières semaines",
            "by_station": metrics_by_station(
                split.test["station_id"], split.test[TARGET], four_weeks.to_numpy()
            ),
        }

    for mode, include_lags in (("calendar", False), ("enriched", True)):
        numeric, categorical = _available_features(frame, include_lags)
        feature_columns = [*numeric, *categorical]
        if include_lags:
            train_rows = split.train.dropna(subset=["lag_168"])
            validation_rows = split.validation.dropna(subset=["lag_168"])
            test_rows = split.test.dropna(subset=["lag_168"])
        else:
            train_rows, validation_rows, test_rows = split.train, split.validation, split.test
        if test_rows.empty or train_rows.empty:
            continue
        for model_name, estimator in _models(cfg).items():
            name = f"{model_name}_{mode}"
            pipeline = Pipeline(
                [("preprocess", _preprocessor(numeric, categorical)), ("model", estimator)]
            )
            pipeline.fit(train_rows[feature_columns], train_rows[TARGET])
            validation_pred = np.clip(pipeline.predict(validation_rows[feature_columns]), 0, None)
            test_pred = np.clip(pipeline.predict(test_rows[feature_columns]), 0, None)
            artifact = {
                "pipeline": pipeline,
                "feature_columns": feature_columns,
                "mode": mode,
                "target": TARGET,
                "trained_at_utc": report["created_at_utc"],
                "dataset_version": dataset_version,
            }
            joblib.dump(artifact, models_dir / f"{name}.joblib", compress=3)
            report["models"][name] = {
                **regression_metrics(test_rows[TARGET], test_pred),
                "validation": regression_metrics(validation_rows[TARGET], validation_pred),
                "mode": mode,
                "features": feature_columns,
                "n_train": int(len(train_rows)),
                "n_test": int(len(test_rows)),
                "by_station": metrics_by_station(
                    test_rows["station_id"], test_rows[TARGET], test_pred
                ),
            }
            indexed = test_rows[["station_id", "target_hour_utc"]].copy()
            indexed[name] = test_pred
            prediction_rows = prediction_rows.merge(
                indexed, on=["station_id", "target_hour_utc"], how="left", validate="1:1"
            )

    prediction_path = report_path.with_name("test_predictions.parquet")
    prediction_rows.to_parquet(prediction_path, index=False)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report

"""Découpage chronologique et métriques de comptage."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error


@dataclass(frozen=True)
class TemporalSplit:
    train: pd.DataFrame
    validation: pd.DataFrame
    test: pd.DataFrame
    train_end: pd.Timestamp
    validation_end: pd.Timestamp


def chronological_split(
    frame: pd.DataFrame, train_fraction: float = 0.70, validation_fraction: float = 0.15
) -> TemporalSplit:
    """Sépare sur des heures uniques pour qu'une heure ne traverse jamais deux jeux."""

    if frame.empty:
        raise ValueError("Impossible de découper un dataset vide")
    if train_fraction <= 0 or validation_fraction <= 0 or train_fraction + validation_fraction >= 1:
        raise ValueError("Fractions temporelles invalides")
    times = pd.Index(pd.to_datetime(frame["target_hour_utc"], utc=True).unique()).sort_values()
    if len(times) < 24:
        raise ValueError("Au moins 24 heures uniques sont requises")
    train_index = max(1, int(len(times) * train_fraction))
    validation_index = max(
        train_index + 1, int(len(times) * (train_fraction + validation_fraction))
    )
    validation_index = min(validation_index, len(times) - 1)
    train_end = times[train_index - 1]
    validation_end = times[validation_index - 1]
    timestamps = pd.to_datetime(frame["target_hour_utc"], utc=True)
    train = frame.loc[timestamps <= train_end].copy()
    validation = frame.loc[(timestamps > train_end) & (timestamps <= validation_end)].copy()
    test = frame.loc[timestamps > validation_end].copy()
    if train.empty or validation.empty or test.empty:
        raise ValueError("Un des jeux chronologiques est vide")
    return TemporalSplit(train, validation, test, train_end, validation_end)


def regression_metrics(y_true: pd.Series | np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    predicted = np.clip(np.asarray(y_pred, dtype=float), 0, None)
    actual = np.asarray(y_true, dtype=float)
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(mean_squared_error(actual, predicted) ** 0.5),
    }


def metrics_by_station(
    station_ids: pd.Series, y_true: pd.Series, y_pred: np.ndarray
) -> list[dict[str, Any]]:
    frame = pd.DataFrame(
        {
            "station_id": station_ids.astype(str).to_numpy(),
            "actual": y_true.to_numpy(),
            "predicted": y_pred,
        }
    )
    rows: list[dict[str, Any]] = []
    for station_id, group in frame.groupby("station_id"):
        rows.append(
            {
                "station_id": station_id,
                "n": len(group),
                **regression_metrics(group["actual"], group["predicted"].to_numpy()),
            }
        )
    return rows


def naive_weekly_predictions(train: pd.DataFrame, evaluation: pd.DataFrame) -> np.ndarray:
    """Utilise t-168, avec repli moyenne station × jour × heure appris sur train."""

    fallback = (
        train.groupby(["station_id", "day_of_week", "hour"])["departures_count"].mean().to_dict()
    )
    station_mean = train.groupby("station_id")["departures_count"].mean().to_dict()
    global_mean = float(train["departures_count"].mean())
    predictions = []
    for row in evaluation.itertuples(index=False):
        lag = getattr(row, "lag_168", np.nan)
        if pd.notna(lag):
            predictions.append(float(lag))
            continue
        key = (str(row.station_id), int(row.day_of_week), int(row.hour))
        predictions.append(
            float(fallback.get(key, station_mean.get(str(row.station_id), global_mean)))
        )
    return np.asarray(predictions)

"""Évalue la prévision de toutes les stations : validation, puis test unique, puis mois par mois.

Les trois candidats sont comparés sur la validation seule. Le choix est écrit dans
``reports/network_choice.json`` et les autres étapes le relisent.
"""

from __future__ import annotations

import argparse
import json
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from smart_mobility.config import settings
from smart_mobility.evaluate import regression_metrics
from smart_mobility.network import BASE_FEATURES, FULL_FEATURES, LAGS, NetworkData

# Mêmes dates que l'évaluation des dix stations pilotes.
VALIDATION_START = pd.Timestamp("2026-05-22T17:00Z")
TEST_START = pd.Timestamp("2026-08-18T16:00Z")
STANDARD = {"learning_rate": 0.07, "max_iter": 180, "max_leaf_nodes": 31, "l2_regularization": 0.1}
LARGE = {**STANDARD, "max_iter": 500, "max_leaf_nodes": 127}
CANDIDATES = {
    "base": (BASE_FEATURES, STANDARD),
    "with_calendar": (FULL_FEATURES, STANDARD),
    "with_calendar_large": (FULL_FEATURES, LARGE),
}


def load() -> NetworkData:
    return NetworkData.build(
        pd.read_parquet(settings.processed_dir / "network_hourly.parquet"),
        pd.read_parquet(settings.processed_dir / "weather_hourly.parquet"),
        pd.read_parquet(settings.raw_dir / "stations_latest.parquet"),
        settings.reference_dir,
    )


def fit(data: NetworkData, end: pd.Timestamp, features: list[str], params: dict):
    cells = data.cells(None, end)
    mean = data.station_mean(end)
    model = HistGradientBoostingRegressor(random_state=42, **params)
    model.fit(data.matrix(cells, features, mean), data.target(cells))
    return model, mean


def predict(data: NetworkData, model, cells: tuple, features: list[str], mean) -> np.ndarray:
    return np.clip(model.predict(data.matrix(cells, features, mean)), 0, None)


def score(target: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    share = float(np.abs(target - predicted).sum() / target.sum())
    return {**regression_metrics(target, predicted), "error_share": share}


def write(name: str, content: object) -> None:
    path = settings.reports_dir / name
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")


def validate(data: NetworkData) -> None:
    cells = data.cells(VALIDATION_START, TEST_START)
    target = data.target(cells)
    mean = data.station_mean(VALIDATION_START)
    scores = {name: score(target, value) for name, value in data.baselines(cells, mean).items()}
    print(json.dumps(scores), flush=True)
    for name, (features, params) in CANDIDATES.items():
        started = time.time()
        model, mean = fit(data, VALIDATION_START, features, params)
        scores[name] = score(target, predict(data, model, cells, features, mean))
        print(name, scores[name], f"{time.time() - started:.0f} s", flush=True)
    chosen = min(CANDIDATES, key=lambda name: scores[name]["mae"])
    write("network_choice.json", {"chosen": chosen, "n": len(target), "validation": scores})
    print("Choix :", chosen)


def chosen_candidate() -> tuple[str, list[str], dict]:
    choice = json.loads((settings.reports_dir / "network_choice.json").read_text("utf-8"))["chosen"]
    return choice, *CANDIDATES[choice]


def final_test(data: NetworkData) -> None:
    path = settings.reports_dir / "network_test.json"
    if path.exists():
        raise SystemExit("Le test final a déjà été lancé ; son résultat n'est pas remplacé.")
    name, features, params = chosen_candidate()
    cells = data.cells(TEST_START, None)
    target = data.target(cells)
    predictions = data.baselines(cells, data.station_mean(VALIDATION_START))
    without_lags = [feature for feature in features if feature not in LAGS]
    for label, columns in (("model", features), ("model_without_recent_trips", without_lags)):
        model, mean = fit(data, VALIDATION_START, columns, params)
        predictions[label] = predict(data, model, cells, columns, mean)
        joblib.dump(
            {"model": model, "features": columns, "station_mean": mean},
            settings.models_dir / f"network_{label}.joblib",
            compress=3,
        )
    result = {label: score(target, value) for label, value in predictions.items()}
    save_predictions("network_test.parquet", data, cells, target, predictions)
    write("network_test.json", {"candidate": name, "n": len(target), "scores": result})
    print(json.dumps(result, indent=2))


def save_predictions(name: str, data: NetworkData, cells: tuple, target, predictions) -> None:
    frame = pd.DataFrame(
        {
            "target_hour_utc": data.counts.index[cells[0]],
            "station_id": pd.Categorical.from_codes(cells[1], data.counts.columns),
            "departures_count": target,
            **{label: value.astype("float32") for label, value in predictions.items()},
        }
    )
    frame.to_parquet(settings.reports_dir / name, index=False, compression="zstd")


def monthly(data: NetworkData, months: int) -> None:
    _, features, params = chosen_candidate()
    last = data.counts.index.max().tz_convert(settings.timezone).tz_localize(None).to_period("M")
    rows = []
    for offset in range(months, 0, -1):
        start, end = (
            (last - shift).to_timestamp().tz_localize(settings.timezone).tz_convert("UTC")
            for shift in (offset, offset - 1)
        )
        cells = data.cells(start, end)
        target = data.target(cells)
        model, mean = fit(data, start, features, params)
        predictions = {
            **data.baselines(cells, mean),
            "model": predict(data, model, cells, features, mean),
        }
        scores = {label: score(target, value) for label, value in predictions.items()}
        rows.append({"month": str(last - offset), "n": len(target), "scores": scores})
        print(rows[-1]["month"], {k: round(v["mae"], 3) for k, v in scores.items()}, flush=True)
        write("network_monthly.json", rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluer la prévision de toutes les stations.")
    parser.add_argument("stage", choices=("validation", "test", "monthly"))
    parser.add_argument("--months", type=int, default=12)
    args = parser.parse_args()
    data = load()
    if args.stage == "validation":
        validate(data)
    elif args.stage == "test":
        final_test(data)
    else:
        monthly(data, args.months)


if __name__ == "__main__":
    main()

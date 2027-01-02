"""Modèle à une heure : découpage dans le temps, candidats et comparaison aux références.

Les règles viennent de ``docs/live_forecast.md``, écrites avant d'avoir assez de relevés.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from smart_mobility.availability import HORIZON, RateByLevel, brier, no_change

STATE = [
    "bikes",
    "docks",
    "change_10",
    "change_30",
    "change_60",
    "target_hour",
    "target_is_weekend",
]
FULL = [*STATE, "bikes_day_before_target", "docks_day_before_target", "lat", "lon"]
# Pas d'arrêt anticipé : il tirerait au hasard des exemples voisins dans le temps.
COMMON = {
    "learning_rate": 0.05,
    "min_samples_leaf": 200,
    "l2_regularization": 1.0,
    "early_stopping": False,
    "random_state": 42,
}
SMALL = {**COMMON, "max_iter": 150, "max_leaf_nodes": 15}
LARGE = {**COMMON, "max_iter": 400, "max_leaf_nodes": 31}
CANDIDATES = {"state": (STATE, SMALL), "full": (FULL, SMALL), "full_large": (FULL, LARGE)}
REFERENCES = ("no_change", "past_rate")
METHODS = (*REFERENCES, "model")


@dataclass(frozen=True)
class Periods:
    """Bornes fixées une fois pour toutes ; ``end`` est exclu."""

    validation_start: pd.Timestamp
    test_start: pd.Timestamp
    end: pd.Timestamp

    @classmethod
    def from_examples(cls, examples: pd.DataFrame) -> Periods:
        """60 % des créneaux pour apprendre, 20 % pour choisir, 20 % pour le test final."""

        slots = np.sort(examples["slot"].unique())
        first, second = (pd.Timestamp(slots[int(len(slots) * part)]) for part in (0.6, 0.8))
        return cls(first, second, pd.Timestamp(slots[-1]) + pd.Timedelta(minutes=10))

    def train(self, examples: pd.DataFrame) -> pd.DataFrame:
        return before(examples, self.validation_start)

    def validation(self, examples: pd.DataFrame) -> pd.DataFrame:
        return before(examples[examples["slot"] >= self.validation_start], self.test_start)

    def before_test(self, examples: pd.DataFrame) -> pd.DataFrame:
        return before(examples, self.test_start)

    def test(self, examples: pd.DataFrame) -> pd.DataFrame:
        return examples[(examples["slot"] >= self.test_start) & (examples["slot"] < self.end)]


def before(examples: pd.DataFrame, limit: pd.Timestamp) -> pd.DataFrame:
    """Exemples dont le résultat est connu avant ``limit`` : une heure reste donc vide."""

    return examples[examples["slot"] + HORIZON < limit]


def add_features(examples: pd.DataFrame, stations: pd.DataFrame) -> pd.DataFrame:
    """Ajoute la position des stations et le type de jour visé."""

    position = stations.set_index(stations["id"].astype(str))[["lat", "lon"]]
    joined = examples.join(position, on="station_id")
    return joined.assign(target_is_weekend=joined["target_day_of_week"] >= 5)


def fit_model(examples: pd.DataFrame, target: str, candidate: str):
    features, params = CANDIDATES[candidate]
    model = HistGradientBoostingClassifier(**params)
    return model.fit(examples[features].astype("float32"), examples[f"will_be_{target}"])


def predict_model(model, examples: pd.DataFrame, candidate: str) -> np.ndarray:
    features = CANDIDATES[candidate][0]
    return model.predict_proba(examples[features].astype("float32"))[:, 1]


def predict_all(
    past: pd.DataFrame, future: pd.DataFrame, target: str, candidate: str
) -> dict[str, np.ndarray]:
    """Les deux références et le modèle, appris sur les mêmes exemples passés."""

    return {
        "no_change": no_change(future, target),
        "past_rate": RateByLevel(target).fit(past).predict(future),
        "model": predict_model(fit_model(past, target, candidate), future, candidate),
    }


def gain_interval(
    days: np.ndarray, errors: np.ndarray, reference: np.ndarray, draws: int = 2000
) -> list[float]:
    """Intervalle à 95 % de la part d'erreur en moins, en rééchantillonnant des jours entiers."""

    sums = pd.DataFrame({"model": errors, "reference": reference}).groupby(days).sum().to_numpy()
    picks = np.random.default_rng(42).integers(0, len(sums), size=(draws, len(sums)))
    totals = sums[picks].sum(axis=1)
    totals = totals[totals[:, 1] > 0]
    return [float(v) for v in np.quantile(1 - totals[:, 0] / totals[:, 1], [0.025, 0.975])]


def evaluate(examples: pd.DataFrame, target: str, predictions: dict[str, np.ndarray]) -> dict:
    """Scores de Brier sur toutes les stations, puis sur celles pas encore vides (ou pleines)."""

    outcome = examples[f"will_be_{target}"].to_numpy(dtype=float)
    days = examples["slot"].dt.floor("D").to_numpy()
    result = {}
    for scope, mask in (
        ("all", np.ones(len(examples), dtype=bool)),
        ("useful", ~examples[f"is_{target}"].to_numpy(dtype=bool)),
    ):
        errors = {name: (predictions[name] - outcome)[mask] ** 2 for name in METHODS}
        scores = {name: brier(outcome[mask], predictions[name][mask]) for name in METHODS}
        result[scope] = {
            "n": int(mask.sum()),
            "events": int(outcome[mask].sum()),
            "days": len(np.unique(days[mask])),
            "brier": scores,
            "gain": {
                name: {
                    "value": 1 - scores["model"] / scores[name] if scores[name] else None,
                    "interval": gain_interval(days[mask], errors["model"], errors[name]),
                }
                for name in REFERENCES
                if scores[name]
            },
        }
    return result


def beats_references(result: dict) -> bool:
    """Condition de publication : un score plus bas que chacune des deux références."""

    scores = result["all"]["brier"]
    return all(scores["model"] < scores[name] for name in REFERENCES)

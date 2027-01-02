"""Prévision à une heure : la station sera-t-elle vide ou pleine ?

Un exemple associe l'état d'une station à l'instant ``t`` à son état réel à ``t + 60 min``. Un
relevé manquant ne donne aucun exemple : rien n'est comblé.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from smart_mobility.config import settings
from smart_mobility.live import parse_line

SLOT = pd.Timedelta(minutes=10)
HORIZON = pd.Timedelta(minutes=60)
TARGETS = {"empty": "bikes", "full": "docks"}


def read_snapshots(directory: Path) -> pd.DataFrame:
    """Relit les relevés, rangés par créneau de dix minutes ; un seul relevé par créneau."""

    rows = [
        row
        for path in sorted(directory.glob("*.csv"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
        for row in parse_line(line)
    ]
    columns = ["slot", "station_id", "collected_at_utc", "bikes", "docks", "is_open"]
    if not rows:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(rows)
    frame["collected_at_utc"] = pd.to_datetime(frame["collected_at_utc"], utc=True)
    frame["slot"] = frame["collected_at_utc"].dt.round(SLOT)
    frame = frame.sort_values(["collected_at_utc", "station_id"])
    return frame.drop_duplicates(["slot", "station_id"])[columns].reset_index(drop=True)


def build_examples(snapshots: pd.DataFrame) -> pd.DataFrame:
    """Un exemple par station et par créneau dont l'état est connu une heure plus tard.

    Les deux états doivent venir d'une station ouverte. Les variables n'utilisent que ``t`` ou avant.
    """

    opened = snapshots[snapshots["is_open"]]
    state = opened[["slot", "station_id", "bikes", "docks"]]

    def at(offset: pd.Timedelta, suffix: str) -> pd.DataFrame:
        """État observé à ``t + offset``, ramené sur la ligne de ``t``."""

        shifted = state.assign(slot=state["slot"] - offset)
        return shifted.rename(columns={"bikes": f"bikes_{suffix}", "docks": f"docks_{suffix}"})

    keys = ["slot", "station_id"]
    examples = state.merge(at(HORIZON, "later"), on=keys)
    for minutes in (10, 30, 60):
        past = at(-pd.Timedelta(minutes=minutes), f"{minutes}_ago")
        examples = examples.merge(past.drop(columns=f"docks_{minutes}_ago"), on=keys, how="left")
        examples[f"change_{minutes}"] = examples["bikes"] - examples.pop(f"bikes_{minutes}_ago")
    yesterday = at(-pd.Timedelta(hours=23), "day_before_target")
    examples = examples.merge(yesterday, on=keys, how="left")
    local = (examples["slot"] + HORIZON).dt.tz_convert(settings.timezone)
    examples["target_hour"] = local.dt.hour + local.dt.minute / 60
    examples["target_day_of_week"] = local.dt.day_of_week
    for name, column in TARGETS.items():
        examples[f"is_{name}"] = examples[column] == 0
        examples[f"will_be_{name}"] = examples.pop(f"{column}_later") == 0
    return examples.sort_values(keys).reset_index(drop=True)


def no_change(examples: pd.DataFrame, target: str) -> np.ndarray:
    """Première référence : la station reste vide (ou pleine) si elle l'est déjà."""

    return examples[f"is_{target}"].to_numpy(dtype=float)


class RateByLevel:
    """Seconde référence : fréquence observée dans le passé pour le même nombre de vélos.

    « Parmi les fois où il restait deux vélos, combien de stations étaient vides une heure après ? »
    """

    def __init__(self, target: str, max_level: int = 15) -> None:
        self.target, self.column, self.max_level = target, TARGETS[target], max_level
        self.rates = pd.Series(dtype=float)
        self.overall = float("nan")

    def fit(self, examples: pd.DataFrame) -> RateByLevel:
        outcome = examples[f"will_be_{self.target}"].astype(float)
        self.overall = float(outcome.mean())
        grouped = outcome.groupby(examples[self.column].clip(upper=self.max_level))
        # Vingt observations fictives à la moyenne évitent des taux extrêmes sur peu de cas.
        self.rates = (grouped.sum() + 20 * self.overall) / (grouped.size() + 20)
        return self

    def predict(self, examples: pd.DataFrame) -> np.ndarray:
        level = examples[self.column].clip(upper=self.max_level)
        return level.map(self.rates).fillna(self.overall).to_numpy(dtype=float)


def brier(outcome: np.ndarray, probability: np.ndarray) -> float:
    """Écart quadratique moyen entre la probabilité annoncée et ce qui est arrivé (0 : parfait)."""

    return float(np.mean((np.asarray(probability) - np.asarray(outcome, dtype=float)) ** 2))


def coverage(snapshots: pd.DataFrame, examples: pd.DataFrame, since: pd.Timestamp) -> dict:
    """Relevés reçus et attendus depuis ``since``, et jours réellement utilisables."""

    slots = snapshots.loc[snapshots["slot"] >= since, "slot"]
    expected = 0 if slots.empty else int((slots.max() - since) / SLOT) + 1
    per_day = pd.Timedelta(days=1) / SLOT
    return {
        "since_utc": since.isoformat(),
        "received": int(slots.nunique()),
        "expected": expected,
        "usable_days": round(examples["slot"].nunique() / per_day, 2),
    }

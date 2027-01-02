"""Écrit des relevés SIMULÉS, au format réel, pour répéter l'entraînement avant les vrais.

Les stations de bureaux se remplissent le matin, celles d'habitation se vident. Une panne de trois
heures et des stations fermées vérifient que les trous sont supportés.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from smart_mobility.config import settings


def simulate(days: int, start: pd.Timestamp, station_ids: list[str], seed: int = 0):
    """Renvoie les créneaux, les vélos, les places et l'ouverture, par créneau et par station."""

    random = np.random.default_rng(seed)
    slots = pd.date_range(start, periods=days * 144, freq="10min")
    local = slots.tz_convert(settings.timezone)
    hour, working = local.hour + local.minute / 60, local.day_of_week < 5
    morning = np.exp(-(((hour - 8.5) / 1.2) ** 2)) * working
    evening = np.exp(-(((hour - 18) / 1.5) ** 2)) * working
    activity = 0.1 + 0.9 * ((hour > 7) & (hour < 22))
    count = len(station_ids)
    capacity = random.integers(12, 40, count)
    office = random.uniform(-1, 1, count)
    size = random.gamma(2, 0.35, count)
    bikes = np.empty((len(slots), count), dtype=int)
    level = random.integers(0, capacity + 1)
    for step in range(len(slots)):
        flow = office * (morning[step] - evening[step])
        arrivals = random.poisson(size * (activity[step] + 2 * np.clip(flow, 0, None)))
        departures = random.poisson(size * (activity[step] + 2 * np.clip(-flow, 0, None)))
        level = np.clip(level + arrivals - departures, 0, capacity)
        # Les camions ramènent parfois une station vers son milieu.
        level = np.where(random.random(count) < 0.004, capacity // 2, level)
        bikes[step] = level
    is_open = np.ones_like(bikes, dtype=bool)
    is_open[200:500, :3] = False
    return slots, bikes, capacity - bikes, is_open


def main() -> None:
    parser = argparse.ArgumentParser(description="Simuler des relevés.")
    parser.add_argument("--output", type=Path, required=True, help="Dossier neuf, hors de data/")
    parser.add_argument("--days", type=int, default=22)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    (args.output / "SIMULATED").write_text("Relevés simulés, sans valeur réelle.\n", "utf-8")
    stations = json.loads((settings.project_root / "site/stations.json").read_text("utf-8"))
    ids = [station["id"] for station in stations]
    start = pd.Timestamp("2027-01-02T10:00Z")
    slots, bikes, docks, is_open = simulate(args.days, start, ids, args.seed)
    for step, slot in enumerate(slots):
        if 1000 <= step < 1018:  # Panne de trois heures.
            continue
        cells = " ".join(
            f"{station}:{b}:{d}:{int(o)}"
            for station, b, d, o in zip(ids, bikes[step], docks[step], is_open[step], strict=True)
        )
        with (args.output / f"{slot:%Y-%m-%d}.csv").open("a", encoding="utf-8") as stream:
            stream.write(f"{slot:%Y-%m-%dT%H:%M:%SZ},{cells}\n")
    print(f"{args.days} jours simulés pour {len(ids)} stations -> {args.output}")


if __name__ == "__main__":
    main()

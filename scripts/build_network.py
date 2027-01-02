"""Prépare la demande horaire de toutes les stations et les calendriers officiels."""

from __future__ import annotations

import json

from smart_mobility.calendars import fetch_public_holidays, fetch_school_breaks
from smart_mobility.config import settings
from smart_mobility.features import aggregate_hourly_departures
from smart_mobility.history import read_history
from smart_mobility.network import count_departures
from smart_mobility.sources.trips import valid_trips


def main() -> None:
    settings.ensure_directories()
    settings.reference_dir.mkdir(parents=True, exist_ok=True)
    trips = valid_trips(read_history(settings.history_dir))
    if trips.empty:
        raise SystemExit("Aucun trajet réel. Lancez d'abord scripts/fetch_history.py.")
    counts = count_departures(aggregate_hourly_departures(trips))
    counts.to_parquet(settings.processed_dir / "network_hourly.parquet")

    years = list(range(counts.index.min().year, counts.index.max().year + 2))
    fetch_public_holidays(years).to_csv(
        settings.reference_dir / "public_holidays.csv", index=False, lineterminator="\n"
    )
    fetch_school_breaks(f"{years[0]}-03-01").to_csv(
        settings.reference_dir / "school_breaks.csv", index=False, lineterminator="\n"
    )
    known = counts.notna()
    report = {
        "stations": counts.shape[1],
        "hours": counts.shape[0],
        "first_hour_utc": counts.index.min().isoformat(),
        "last_hour_utc": counts.index.max().isoformat(),
        "known_cells": int(known.sum().sum()),
        "known_share": float(known.mean().mean()),
        "departures": int(counts.sum().sum()),
        "mean_per_station_hour": float(counts.stack().mean()),
        "zero_share": float((counts.stack() == 0).mean()),
    }
    (settings.reports_dir / "network_quality.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

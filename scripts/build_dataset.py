"""Construit les agrégats horaires, sélectionne les pilotes et joint la météo réelle."""

from __future__ import annotations

import argparse
import hashlib
import json

import pandas as pd

from smart_mobility.config import settings
from smart_mobility.features import (
    aggregate_hourly_departures,
    build_supervised_dataset,
    complete_valid_hours,
    find_missing_days,
    find_missing_hours,
    mask_missing,
    select_pilot_stations,
)
from smart_mobility.history import read_history
from smart_mobility.quality import hourly_quality_report, trip_quality_report
from smart_mobility.sources.gbfs import GBFSClient
from smart_mobility.sources.trips import valid_trips
from smart_mobility.sources.weather import WeatherClient


def main() -> None:
    parser = argparse.ArgumentParser(description="Construire le dataset horaire supervisé.")
    parser.add_argument(
        "--pilot-count", type=int, default=settings.pilot_count, choices=range(8, 13)
    )
    parser.add_argument("--skip-weather", action="store_true")
    parser.add_argument(
        "--keep-pilots",
        action="store_true",
        help="Garder les stations de pilot_stations.csv au lieu de les choisir à nouveau",
    )
    args = parser.parse_args()
    settings.ensure_directories()

    history = read_history(settings.history_dir)
    trips = valid_trips(history)
    if trips.empty:
        raise SystemExit("Aucun trajet réel. Lancez d'abord scripts/fetch_history.py.")
    hourly_observed = aggregate_hourly_departures(trips)

    stations_path = settings.raw_dir / "stations_latest.parquet"
    if stations_path.exists():
        stations = pd.read_parquet(stations_path)
    else:
        stations = GBFSClient().fetch_station_information()
    pilots_path = settings.processed_dir / "pilot_stations.csv"
    if args.keep_pilots:
        pilots = pd.read_csv(pilots_path, dtype={"station_id": str})
    else:
        pilots = select_pilot_stations(hourly_observed, stations, args.pilot_count)
    pilot_ids = pilots["station_id"].astype(str).tolist()
    pilot_observed = hourly_observed.loc[hourly_observed["station_id"].isin(pilot_ids)]
    missing_days = find_missing_days(hourly_observed)
    missing_hours = find_missing_hours(hourly_observed)
    hourly = mask_missing(
        complete_valid_hours(pilot_observed, pilot_ids), missing_days, missing_hours
    )

    weather = None
    if not args.skip_weather:
        start = hourly["target_hour_local"].min().date()
        end = hourly["target_hour_local"].max().date()
        weather, raw_weather = WeatherClient().fetch_history(start, end)
        WeatherClient.save_cache(
            raw_weather, settings.raw_dir / "weather_history.json", "historique réanalysé"
        )
        weather.to_parquet(settings.processed_dir / "weather_hourly.parquet", index=False)

    dataset = build_supervised_dataset(hourly, weather)
    dataset_path = settings.processed_dir / "hourly_departures.parquet"
    dataset.to_parquet(dataset_path, index=False)
    if not args.keep_pilots:
        pilots.to_csv(pilots_path, index=False)
    version_payload = pd.util.hash_pandas_object(
        dataset[["station_id", "target_hour_utc", "departures_count"]], index=False
    ).values.tobytes()
    version = hashlib.sha256(version_payload).hexdigest()[:16]
    report = {
        "dataset_version": version,
        "trips_rejected_duration": len(history) - len(trips),
        "trips": trip_quality_report(trips),
        "hourly": hourly_quality_report(dataset),
        "pilot_station_ids": pilot_ids,
        "zero_fill_rule": "intervalle contigu extrait, première et dernière heures exclues",
        "missing_days": [day.date().isoformat() for day in missing_days],
        "missing_day_rule": "total réseau inférieur à 5 % de la médiane quotidienne, jours de Lille",
        "missing_hours_utc": [hour.isoformat() for hour in missing_hours],
        "missing_hour_rule": "au moins 3 heures de suite sous 5 % du total habituel du réseau",
        "weather": "historique réanalysé Open-Meteo" if weather is not None else "non joint",
    }
    quality_path = settings.reports_dir / "data_quality.json"
    quality_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"dataset": str(dataset_path), **report}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

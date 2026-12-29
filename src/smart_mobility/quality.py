"""Indicateurs de qualité reproductibles pour données brutes et agrégées."""

from __future__ import annotations

from typing import Any

import pandas as pd


def trip_quality_report(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty:
        return {"rows": 0, "status": "empty"}
    duration = frame["duration_minutes"]
    return {
        "rows": int(len(frame)),
        "unique_trip_ids": int(frame["trip_id"].nunique()),
        "duplicate_trip_ids": int(frame["trip_id"].duplicated().sum()),
        "missing_start_station": int(frame["start_station_id"].isna().sum()),
        "missing_start_time": int(frame["started_at_utc"].isna().sum()),
        "negative_duration": int((duration < 0).sum()),
        "duration_over_24h": int((duration > 24 * 60).sum()),
        "first_start_utc": frame["started_at_utc"].min().isoformat(),
        "last_start_utc": frame["started_at_utc"].max().isoformat(),
        "stations": int(frame["start_station_id"].nunique()),
    }


def hourly_quality_report(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty:
        return {"rows": 0, "status": "empty"}
    duplicates = frame.duplicated(["station_id", "target_hour_utc"]).sum()
    return {
        "rows": int(len(frame)),
        "stations": int(frame["station_id"].nunique()),
        "first_hour_utc": frame["target_hour_utc"].min().isoformat(),
        "last_hour_utc": frame["target_hour_utc"].max().isoformat(),
        "duplicate_station_hours": int(duplicates),
        "missing_target": int(frame["departures_count"].isna().sum()),
        "negative_target": int((frame["departures_count"] < 0).sum()),
        "zero_hours_rate": float((frame["departures_count"] == 0).mean()),
    }

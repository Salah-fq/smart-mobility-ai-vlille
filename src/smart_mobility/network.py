"""Demande horaire de toutes les stations, en tableaux heures × stations.

Avec 267 stations et 14 000 heures, une ligne par couple donnerait 3,8 millions de lignes : les
variables restent en tableaux et seules les lignes utiles sont assemblées, en 32 bits.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from smart_mobility.calendars import daily_calendar
from smart_mobility.config import settings
from smart_mobility.features import find_missing_days, find_missing_hours

CLOSED_AFTER_DAYS = 7

TIME = ["hour", "day_of_week", "is_weekend", "month", "hour_sin", "hour_cos", "dow_sin", "dow_cos"]
WEATHER = ["temperature_2m", "precipitation", "wind_speed_10m"]
STATION = ["lat", "lon", "capacity", "station_mean"]
LAGS = ["lag_1", "lag_24", "lag_168", "rolling_mean_24", "rolling_mean_168", "mean_4_weeks"]
CALENDAR = [
    "is_holiday",
    "is_school_break",
    "holiday_yesterday",
    "holiday_tomorrow",
    "holiday_last_week",
    "year_sin",
    "year_cos",
]
BASE_FEATURES = [*TIME, *WEATHER, *STATION, *LAGS]
FULL_FEATURES = [*BASE_FEATURES, *CALENDAR]


def _local_naive(hours: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return hours.tz_convert(settings.timezone).tz_localize(None)


def count_departures(hourly: pd.DataFrame) -> pd.DataFrame:
    """Tableau des emprunts ; NaN lors d'une panne de la source ou d'une station fermée."""

    wide = hourly.pivot(index="target_hour_utc", columns="station_id", values="departures_count")
    hours = pd.date_range(wide.index.min(), wide.index.max(), freq="h")[1:-1]
    wide = wide.reindex(hours).fillna(0).astype("float32")
    days = pd.Series(_local_naive(hours).floor("D"), index=hours)
    missing = days.isin(find_missing_days(hourly)) | hours.isin(find_missing_hours(hourly))
    wide[missing.to_numpy()] = np.nan
    return wide.mask(closed_hours(wide, days))


def closed_hours(wide: pd.DataFrame, days: pd.Series) -> pd.DataFrame:
    """Station jugée fermée : au moins sept jours connus de suite sans aucun emprunt."""

    daily = wide.groupby(days).sum(min_count=1)
    closed = pd.DataFrame(False, index=daily.index, columns=daily.columns)
    for station in daily:
        known = daily[station].dropna()
        empty = known == 0
        run = (empty != empty.shift()).cumsum()
        long_run = empty.groupby(run).transform("size") >= CLOSED_AFTER_DAYS
        closed.loc[known.index, station] = empty & long_run
    return closed.reindex(days.to_numpy()).set_axis(wide.index)


@dataclass
class NetworkData:
    """Variables du réseau : par heure (T), par station (S) ou par heure et station (T × S)."""

    counts: pd.DataFrame
    by_hour: dict[str, np.ndarray]
    by_station: dict[str, np.ndarray]
    by_cell: dict[str, np.ndarray]

    @classmethod
    def build(
        cls,
        counts: pd.DataFrame,
        weather: pd.DataFrame,
        stations: pd.DataFrame,
        reference_dir: Path,
    ) -> NetworkData:
        hours = counts.index
        local = _local_naive(hours)
        calendar = daily_calendar(local.floor("D").unique(), reference_dir)
        by_hour = {
            "hour": local.hour,
            "day_of_week": local.day_of_week,
            "is_weekend": local.day_of_week >= 5,
            "month": local.month,
            "hour_sin": np.sin(2 * np.pi * local.hour / 24),
            "hour_cos": np.cos(2 * np.pi * local.hour / 24),
            "dow_sin": np.sin(2 * np.pi * local.day_of_week / 7),
            "dow_cos": np.cos(2 * np.pi * local.day_of_week / 7),
            "year_sin": np.sin(2 * np.pi * local.day_of_year / 365.25),
            "year_cos": np.cos(2 * np.pi * local.day_of_year / 365.25),
        }
        by_hour |= {name: calendar[name].reindex(local.floor("D")) for name in calendar}
        aligned = weather.set_index("target_hour_utc")[WEATHER].reindex(hours)
        by_hour |= {name: aligned[name] for name in WEATHER}
        info = stations.assign(station_id=stations["station_id"].astype(str))
        info = info.set_index("station_id").reindex(counts.columns)
        same_hour = np.stack([counts.shift(168 * week).to_numpy() for week in range(1, 5)])
        known = (~np.isnan(same_hour)).sum(axis=0)
        four_weeks = np.where(
            known > 0, np.nansum(same_hour, axis=0) / np.maximum(known, 1), np.nan
        )
        past = counts.shift(1)
        by_cell = {
            "lag_1": past,
            "lag_24": counts.shift(24),
            "lag_168": counts.shift(168),
            "rolling_mean_24": past.rolling(24, min_periods=6).mean(),
            "rolling_mean_168": past.rolling(168, min_periods=24).mean(),
            "mean_4_weeks": four_weeks,
        }
        as_float = {
            group: {name: np.asarray(values, dtype="float32") for name, values in items.items()}
            for group, items in (
                ("hour", by_hour),
                ("station", {name: info[name] for name in ("lat", "lon", "capacity")}),
                ("cell", by_cell),
            )
        }
        return cls(counts, as_float["hour"], as_float["station"], as_float["cell"])

    def cells(self, start: pd.Timestamp | None, end: pd.Timestamp | None) -> tuple:
        """Couples (heure, station) dont la cible est connue, ``start`` inclus et ``end`` exclu."""

        index = self.counts.index
        inside = np.ones(len(index), dtype=bool)
        if start is not None:
            inside &= index >= start
        if end is not None:
            inside &= index < end
        known = ~np.isnan(self.counts.to_numpy()) & inside[:, None]
        return np.nonzero(known)

    def target(self, cells: tuple) -> np.ndarray:
        return self.counts.to_numpy()[cells]

    def matrix(self, cells: tuple, features: list[str], station_mean: np.ndarray) -> np.ndarray:
        """Assemble les variables ; ``station_mean`` doit venir de l'apprentissage seul."""

        rows, columns = cells
        result = np.empty((len(rows), len(features)), dtype="float32")
        for position, name in enumerate(features):
            if name == "station_mean":
                result[:, position] = station_mean[columns]
            elif name in self.by_hour:
                result[:, position] = self.by_hour[name][rows]
            elif name in self.by_station:
                result[:, position] = self.by_station[name][columns]
            else:
                result[:, position] = self.by_cell[name][cells]
        return result

    def station_mean(self, end: pd.Timestamp) -> np.ndarray:
        """Demande moyenne par station avant ``end`` ; NaN pour une station encore inconnue."""

        past = self.counts.loc[self.counts.index < end]
        return past.mean().to_numpy(dtype="float32")

    def baselines(self, cells: tuple, station_mean: np.ndarray) -> dict[str, np.ndarray]:
        """Références simples, avec repli sur la moyenne de la station, puis zéro."""

        level = np.nan_to_num(station_mean[cells[1]])
        four_weeks = self.by_cell["mean_4_weeks"][cells]
        four_weeks = np.where(np.isnan(four_weeks), level, four_weeks)
        last_week = self.by_cell["lag_168"][cells]
        return {
            "last_week": np.where(np.isnan(last_week), four_weeks, last_week),
            "mean_4_weeks": four_weeks,
        }

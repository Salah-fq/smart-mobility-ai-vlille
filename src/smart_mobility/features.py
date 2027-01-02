"""Construction de la cible horaire et des variables sans fuite temporelle."""

from __future__ import annotations

import numpy as np
import pandas as pd

from smart_mobility.config import settings


def aggregate_hourly_departures(trips: pd.DataFrame) -> pd.DataFrame:
    """Compte les départs par station et heure UTC, puis expose l'heure locale."""

    if trips.empty:
        return pd.DataFrame(
            columns=["station_id", "target_hour_utc", "target_hour_local", "departures_count"]
        )
    required = {"start_station_id", "started_at_utc"}
    if missing := required - set(trips.columns):
        raise ValueError(f"Colonnes de trajets manquantes: {sorted(missing)}")
    frame = trips.dropna(subset=list(required)).copy()
    frame["target_hour_utc"] = pd.to_datetime(frame["started_at_utc"], utc=True).dt.floor("h")
    result = (
        frame.groupby(["start_station_id", "target_hour_utc"], observed=True)
        .size()
        .rename("departures_count")
        .reset_index()
        .rename(columns={"start_station_id": "station_id"})
    )
    result["station_id"] = result["station_id"].astype(str)
    result["target_hour_local"] = result["target_hour_utc"].dt.tz_convert(settings.timezone)
    return result[["station_id", "target_hour_local", "target_hour_utc", "departures_count"]]


def complete_valid_hours(hourly: pd.DataFrame, station_ids: list[str]) -> pd.DataFrame:
    """Complète par zéro uniquement l'intervalle global effectivement extrait.

    L'appelant doit garantir que l'extraction est contiguë. Les bords incomplets sont
    retirés afin qu'une pagination arrêtée au milieu d'une heure ne crée pas de faux zéro.
    """

    if hourly.empty or not station_ids:
        return hourly.copy()
    start = hourly["target_hour_utc"].min().floor("h") + pd.Timedelta(hours=1)
    end = hourly["target_hour_utc"].max().floor("h") - pd.Timedelta(hours=1)
    if end < start:
        return hourly.iloc[0:0].copy()
    hours = pd.date_range(start, end, freq="h", tz="UTC")
    index = pd.MultiIndex.from_product(
        [[str(value) for value in station_ids], hours], names=["station_id", "target_hour_utc"]
    )
    completed = (
        hourly.set_index(["station_id", "target_hour_utc"])["departures_count"]
        .reindex(index, fill_value=0)
        .rename("departures_count")
        .reset_index()
    )
    completed["target_hour_local"] = completed["target_hour_utc"].dt.tz_convert(settings.timezone)
    return completed[["station_id", "target_hour_local", "target_hour_utc", "departures_count"]]


def _local_days(hours_utc: pd.Series) -> pd.Series:
    """Jour civil à Lille : les pannes de la source suivent les jours locaux."""

    return hours_utc.dt.tz_convert(settings.timezone).dt.tz_localize(None).dt.floor("D")


def find_missing_days(hourly: pd.DataFrame, min_share: float = 0.05) -> list[pd.Timestamp]:
    """Repère les jours locaux où le réseau entier n'a presque aucun emprunt enregistré.

    Un jour est jugé manquant si son total est inférieur à ``min_share`` fois la médiane
    des totaux quotidiens. Fournir toutes les stations, pas seulement les pilotes. Le premier
    et le dernier jour, souvent coupés par l'extraction, ne sont jamais signalés. Le seuil laisse
    passer le 25/12/2025, vrai jour creux à 9 % de la médiane.
    """

    if hourly.empty:
        return []
    totals = hourly.groupby(_local_days(hourly["target_hour_utc"]))["departures_count"].sum()
    totals = totals.reindex(pd.date_range(totals.index.min(), totals.index.max()), fill_value=0)
    inner = totals.iloc[1:-1]
    return list(inner.index[inner < min_share * totals.median()])


def find_missing_hours(
    hourly: pd.DataFrame, min_share: float = 0.05, min_usual: int = 50, min_run: int = 3
) -> list[pd.Timestamp]:
    """Repère les pannes de quelques heures, en UTC.

    Une heure est suspecte si le réseau compte moins de ``min_share`` de son total habituel pour
    le même jour de semaine et la même heure, lorsque ce total habituel atteint ``min_usual``.
    Seules les suites d'au moins ``min_run`` heures suspectes sont retenues.
    """

    if hourly.empty:
        return []
    totals = hourly.groupby("target_hour_utc")["departures_count"].sum()
    hours = pd.date_range(totals.index.min(), totals.index.max(), freq="h")
    totals = totals.reindex(hours, fill_value=0)
    local = hours.tz_convert(settings.timezone)
    usual = totals.groupby([local.day_of_week, local.hour]).transform("median")
    suspect = (usual >= min_usual) & (totals < min_share * usual)
    run = (suspect != suspect.shift()).cumsum()
    long_enough = suspect.groupby(run).transform("size") >= min_run
    return list(totals.index[suspect & long_enough])


def mask_missing(
    hourly: pd.DataFrame,
    missing_days: list[pd.Timestamp],
    missing_hours: list[pd.Timestamp] | None = None,
) -> pd.DataFrame:
    """Remplace la cible par une valeur manquante : l'absence de données n'est pas un zéro."""

    result = hourly.copy()
    missing = _local_days(result["target_hour_utc"]).isin(missing_days)
    missing |= result["target_hour_utc"].isin(missing_hours or [])
    result["departures_count"] = result["departures_count"].astype(float).mask(missing)
    return result


def select_pilot_stations(
    hourly: pd.DataFrame, station_information: pd.DataFrame, count: int = 10
) -> pd.DataFrame:
    """Sélectionne les stations les plus observées qui ont des coordonnées GBFS valides."""

    if not 8 <= count <= 12:
        raise ValueError("Le périmètre pilote doit contenir entre 8 et 12 stations")
    activity = hourly.groupby("station_id", as_index=False).agg(
        total_departures=("departures_count", "sum"), active_hours=("departures_count", "size")
    )
    info = station_information.copy()
    info["station_id"] = info["station_id"].astype(str)
    candidates = activity.merge(info, on="station_id", how="inner", validate="1:1")
    candidates = candidates.dropna(subset=["lat", "lon", "capacity"])
    candidates = candidates.sort_values(
        ["active_hours", "total_departures"], ascending=[False, False]
    ).head(count)
    if len(candidates) < count:
        raise ValueError(f"Seulement {len(candidates)} stations éligibles pour {count} demandées")
    return candidates.reset_index(drop=True)


def add_calendar_features(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    local = pd.to_datetime(result["target_hour_local"])
    result["hour"] = local.dt.hour
    result["day_of_week"] = local.dt.day_of_week
    result["is_weekend"] = (local.dt.day_of_week >= 5).astype(int)
    result["month"] = local.dt.month
    result["hour_sin"] = np.sin(2 * np.pi * result["hour"] / 24)
    result["hour_cos"] = np.cos(2 * np.pi * result["hour"] / 24)
    result["dow_sin"] = np.sin(2 * np.pi * result["day_of_week"] / 7)
    result["dow_cos"] = np.cos(2 * np.pi * result["day_of_week"] / 7)
    return result


def add_lag_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Calcule les lags par station ; toute moyenne glissante est précédée de shift(1)."""

    result = frame.sort_values(["station_id", "target_hour_utc"]).copy()
    grouped = result.groupby("station_id", observed=True)["departures_count"]
    for lag in (1, 24, 168):
        result[f"lag_{lag}"] = grouped.shift(lag)
    result["rolling_mean_24"] = grouped.transform(
        lambda values: values.shift(1).rolling(24, min_periods=6).mean()
    )
    result["rolling_mean_168"] = grouped.transform(
        lambda values: values.shift(1).rolling(168, min_periods=24).mean()
    )
    # Référence simple plus solide que t-168 seul : même heure, quatre dernières semaines.
    same_hour = [grouped.shift(168 * week) for week in range(1, 5)]
    result["mean_4_weeks"] = pd.concat(same_hour, axis=1).mean(axis=1)
    return result


def merge_weather(hourly: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "target_hour_utc",
        "temperature_2m",
        "precipitation",
        "wind_speed_10m",
        "weather_nature",
    ]
    available = [column for column in columns if column in weather.columns]
    return hourly.merge(weather[available], on="target_hour_utc", how="left", validate="m:1")


def build_supervised_dataset(
    hourly: pd.DataFrame, weather: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Assemble les variables, puis retire les heures sans cible connue.

    Le retrait vient après les lags : ils exigent une grille horaire complète.
    """

    result = add_calendar_features(hourly)
    result = add_lag_features(result)
    if weather is not None and not weather.empty:
        result = merge_weather(result, weather)
    result = result.dropna(subset=["departures_count"])
    result["departures_count"] = result["departures_count"].astype(int)
    return result.sort_values(["target_hour_utc", "station_id"]).reset_index(drop=True)

"""Client Open-Meteo historique et prévision, avec cache JSON local."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import requests

from smart_mobility.config import settings
from smart_mobility.utils import build_http_session, utc_now_iso

HOURLY_FIELDS = ("temperature_2m", "precipitation", "wind_speed_10m")


class WeatherError(RuntimeError):
    """Erreur de structure Open-Meteo."""


def parse_hourly_weather(
    payload: dict[str, Any], nature: Literal["historique réanalysé", "prévision"]
) -> pd.DataFrame:
    """Convertit les tableaux horaires parallèles en table horodatée."""

    hourly = payload.get("hourly", {})
    if "time" not in hourly:
        raise WeatherError("Réponse Open-Meteo sans hourly.time")
    frame = pd.DataFrame({key: hourly.get(key) for key in ("time", *HOURLY_FIELDS)})
    frame["target_hour_local"] = pd.to_datetime(frame.pop("time"), errors="coerce")
    frame["target_hour_local"] = frame["target_hour_local"].dt.tz_localize(
        settings.timezone,
        # Open-Meteo renvoie parfois une seule occurrence de 02:00 au passage
        # d'automne. Sans offset source, on choisit explicitement l'heure standard.
        ambiguous=False,
        nonexistent="shift_forward",
    )
    frame["target_hour_utc"] = frame["target_hour_local"].dt.tz_convert("UTC")
    frame["weather_nature"] = nature
    return frame


@dataclass
class WeatherClient:
    """Accès Open-Meteo limité aux variables utiles et mis en cache."""

    timeout: int = settings.http_timeout
    session: requests.Session | None = None

    def _fetch(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        client = self.session or build_http_session()
        response = client.get(endpoint, params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def fetch_history(
        self, start_date: date, end_date: date
    ) -> tuple[pd.DataFrame, dict[str, Any]]:
        params = {
            "latitude": settings.lille_latitude,
            "longitude": settings.lille_longitude,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "hourly": ",".join(HOURLY_FIELDS),
            "timezone": settings.timezone,
        }
        payload = self._fetch(settings.open_meteo_archive_url, params)
        return parse_hourly_weather(payload, "historique réanalysé"), payload

    def fetch_forecast(self, forecast_days: int = 7) -> tuple[pd.DataFrame, dict[str, Any]]:
        params = {
            "latitude": settings.lille_latitude,
            "longitude": settings.lille_longitude,
            "hourly": ",".join(HOURLY_FIELDS),
            "timezone": settings.timezone,
            "forecast_days": forecast_days,
        }
        payload = self._fetch(settings.open_meteo_forecast_url, params)
        return parse_hourly_weather(payload, "prévision"), payload

    @staticmethod
    def save_cache(payload: dict[str, Any], path: Path, kind: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        envelope = {"retrieved_at_utc": utc_now_iso(), "kind": kind, "payload": payload}
        path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")

"""Client et parseurs GBFS V'Lille 2.3."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pandas as pd
import requests

from smart_mobility.config import settings
from smart_mobility.utils import build_http_session


class GBFSError(RuntimeError):
    """Erreur de structure ou de transport GBFS."""


def _stations(payload: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        rows = payload["data"]["stations"]
    except (KeyError, TypeError) as exc:
        raise GBFSError("Réponse GBFS sans data.stations") from exc
    if not isinstance(rows, list):
        raise GBFSError("data.stations doit être une liste")
    return rows


def parse_station_information(payload: dict[str, Any]) -> pd.DataFrame:
    """Normalise les métadonnées de stations, sans inventer de champ."""

    rows = _stations(payload)
    expected = ["station_id", "name", "lat", "lon", "capacity"]
    frame = pd.DataFrame(rows)
    missing = set(expected) - set(frame.columns)
    if missing:
        raise GBFSError(f"Champs station_information manquants: {sorted(missing)}")
    frame = frame.copy()
    frame["station_id"] = frame["station_id"].astype(str)
    for column in ("lat", "lon", "capacity"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame["source_last_updated"] = pd.to_datetime(
        payload.get("last_updated"), unit="s", utc=True, errors="coerce"
    )
    return frame


def parse_station_status(
    payload: dict[str, Any], collected_at: datetime | None = None
) -> pd.DataFrame:
    """Normalise un instantané de disponibilité et conserve sa fraîcheur."""

    rows = _stations(payload)
    expected = [
        "station_id",
        "num_bikes_available",
        "num_docks_available",
        "is_installed",
        "is_renting",
        "is_returning",
        "last_reported",
    ]
    frame = pd.DataFrame(rows)
    missing = set(expected) - set(frame.columns)
    if missing:
        raise GBFSError(f"Champs station_status manquants: {sorted(missing)}")
    frame = frame.copy()
    frame["station_id"] = frame["station_id"].astype(str)
    for column in ("num_bikes_available", "num_docks_available"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("Int64")
    frame["last_reported"] = pd.to_datetime(frame["last_reported"], unit="s", utc=True)
    frame["source_last_updated"] = pd.to_datetime(
        payload.get("last_updated"), unit="s", utc=True, errors="coerce"
    )
    observed = collected_at or datetime.now(UTC)
    frame["collected_at_utc"] = pd.Timestamp(observed).tz_convert("UTC")
    return frame


@dataclass
class GBFSClient:
    """Découvre les feeds avant chaque collecte, conformément au standard GBFS."""

    discovery_url: str = settings.gbfs_discovery_url
    timeout: int = settings.http_timeout
    session: requests.Session | None = None

    def _get(self, url: str) -> dict[str, Any]:
        client = self.session or build_http_session()
        response = client.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def discover(self) -> dict[str, str]:
        payload = self._get(self.discovery_url)
        language_data = payload.get("data", {})
        if not language_data:
            raise GBFSError("Flux de découverte GBFS sans langue")
        feeds = next(iter(language_data.values())).get("feeds", [])
        discovered = {
            feed["name"]: feed["url"] for feed in feeds if "name" in feed and "url" in feed
        }
        required = {"station_information", "station_status"}
        if missing := required - discovered.keys():
            raise GBFSError(f"Feeds GBFS absents: {sorted(missing)}")
        return discovered

    def fetch_station_information(self) -> pd.DataFrame:
        return parse_station_information(self._get(self.discover()["station_information"]))

    def fetch_station_status(self) -> pd.DataFrame:
        return parse_station_status(self._get(self.discover()["station_status"]))

    def fetch_current(self) -> pd.DataFrame:
        """Joint les deux feeds sur l'identifiant GBFS validé."""

        info = self.fetch_station_information()
        status = self.fetch_station_status()
        return info.merge(
            status, on="station_id", how="left", suffixes=("_info", "_status"), validate="1:1"
        )

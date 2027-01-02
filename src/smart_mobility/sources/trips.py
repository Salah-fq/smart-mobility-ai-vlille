"""Client OGC API Features et normalisation des emprunts V'Lille."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pandas as pd
import requests

from smart_mobility.config import settings
from smart_mobility.utils import build_http_session, stable_hash

LOGGER = logging.getLogger(__name__)

TRIP_FIELDS = (
    "id_emprunt",
    "date_heure_debut",
    "date_heure_arrivee",
    "id_station_depart",
    "nom_station_depart",
    "id_station_arrivee",
    "nom_station_arrivee",
    "code_insee_depart",
    "commune_depart",
    "code_insee_arrivee",
    "commune_arrivee",
)


class TripsError(RuntimeError):
    """Erreur de schéma ou de pagination des emprunts."""


def parse_source_time(values: pd.Series) -> pd.Series:
    """Convertit les heures de la source en UTC.

    La source écrit un suffixe ``Z`` (UTC), mais ses heures sont celles de Lille : aucun emprunt
    entre 2 h et 3 h le 29/03/2026, heure supprimée par le passage à l'heure d'été, et une pointe
    du matin à 8 h en juillet comme en novembre. Le suffixe est donc ignoré.
    """

    local = pd.to_datetime(values, utc=True, errors="coerce").dt.tz_localize(None)
    # L'heure doublée du passage à l'heure d'hiver est rattachée à sa première occurrence.
    first = pd.Series(True, index=local.index).to_numpy()
    return local.dt.tz_localize(
        settings.timezone, ambiguous=first, nonexistent="shift_forward"
    ).dt.tz_convert("UTC")


def normalize_features(features: list[dict[str, Any]]) -> pd.DataFrame:
    """Normalise les propriétés OGC et rejette les lignes inutilisables."""

    rows: list[dict[str, Any]] = []
    for feature in features:
        properties = feature.get("properties", {})
        row = {field: properties.get(field) for field in TRIP_FIELDS}
        row["source_feature_id"] = feature.get("id")
        if row["id_emprunt"] is None:
            row["trip_id"] = stable_hash(row)
        else:
            row["trip_id"] = str(row["id_emprunt"])
        rows.append(row)
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    required = {"date_heure_debut", "id_station_depart"}
    if missing := required - set(frame.columns):
        raise TripsError(f"Champs obligatoires absents: {sorted(missing)}")
    frame["started_at_utc"] = parse_source_time(frame["date_heure_debut"])
    frame["ended_at_utc"] = parse_source_time(frame["date_heure_arrivee"])
    frame["start_station_id"] = frame["id_station_depart"].astype("Int64").astype("string")
    frame["end_station_id"] = frame["id_station_arrivee"].astype("Int64").astype("string")
    frame["duration_minutes"] = (
        frame["ended_at_utc"] - frame["started_at_utc"]
    ).dt.total_seconds() / 60
    frame["source"] = "MEL OGC API Features dsp_ilevia:emprunt"
    frame = frame.dropna(subset=["started_at_utc", "start_station_id"])
    frame = frame.drop_duplicates(subset=["trip_id"], keep="last")
    return frame


def valid_trips(frame: pd.DataFrame, max_duration_hours: float = 24.0) -> pd.DataFrame:
    """Écarte les durées négatives ou manifestement aberrantes."""

    if frame.empty:
        return frame.copy()
    duration = frame["duration_minutes"]
    valid = duration.isna() | duration.between(0, max_duration_hours * 60, inclusive="both")
    return frame.loc[valid].copy()


@dataclass
class TripsClient:
    """Lecteur paginé OGC ; la limite explicite évite un téléchargement accidentel massif."""

    items_url: str = settings.trips_items_url
    timeout: int = settings.http_timeout
    session: requests.Session | None = None

    def fetch_page(self, limit: int = 5000, start_index: int = 0) -> dict[str, Any]:
        if not 1 <= limit <= 10000:
            raise ValueError("limit doit être compris entre 1 et 10 000")
        client = self.session or build_http_session()
        response = client.get(
            self.items_url,
            params={"f": "application/json", "limit": limit, "startIndex": start_index},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if "features" not in payload:
            raise TripsError("Réponse OGC sans features")
        return payload

    def iter_pages(
        self, max_records: int, page_size: int = 5000, start_index: int = 0
    ) -> Iterator[tuple[int, dict[str, Any]]]:
        """Itère de façon reprenable sans suivre aveuglément une URL externe."""

        if max_records <= 0:
            raise ValueError("max_records doit être positif")
        offset = start_index
        yielded = 0
        while yielded < max_records:
            request_size = min(page_size, max_records - yielded)
            payload = self.fetch_page(limit=request_size, start_index=offset)
            count = len(payload["features"])
            yield offset, payload
            if count == 0:
                break
            yielded += count
            offset += count
            LOGGER.info("Emprunts récupérés: %s/%s", yielded, max_records)
            if count < request_size:
                break

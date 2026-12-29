from __future__ import annotations

import pandas as pd
import pytest


@pytest.fixture
def gbfs_information_payload() -> dict:
    return {
        "version": "2.3",
        "last_updated": 1_700_000_000,
        "data": {
            "stations": [
                {
                    "station_id": "11",
                    "name": "Nouveau siècle",
                    "lat": 50.63,
                    "lon": 3.06,
                    "capacity": 30,
                }
            ]
        },
    }


@pytest.fixture
def gbfs_status_payload() -> dict:
    return {
        "version": "2.3",
        "last_updated": 1_700_000_100,
        "data": {
            "stations": [
                {
                    "station_id": "11",
                    "num_bikes_available": 7,
                    "num_docks_available": 23,
                    "is_installed": True,
                    "is_renting": True,
                    "is_returning": True,
                    "last_reported": 1_700_000_090,
                }
            ]
        },
    }


@pytest.fixture
def trip_features() -> list[dict]:
    return [
        {
            "type": "Feature",
            "id": "emprunt.1",
            "properties": {
                "id_emprunt": 1,
                "date_heure_debut": "2025-04-01T08:05:00Z",
                "date_heure_arrivee": "2025-04-01T08:20:00Z",
                "id_station_depart": 11,
                "nom_station_depart": "Nouveau siècle",
                "id_station_arrivee": 38,
                "nom_station_arrivee": "Place Casquette",
            },
        },
        {
            "type": "Feature",
            "id": "emprunt.2",
            "properties": {
                "id_emprunt": 2,
                "date_heure_debut": "2025-04-01T08:45:00Z",
                "date_heure_arrivee": "2025-04-03T09:00:00Z",
                "id_station_depart": 11,
                "nom_station_depart": "Nouveau siècle",
                "id_station_arrivee": 38,
                "nom_station_arrivee": "Place Casquette",
            },
        },
    ]


@pytest.fixture
def hourly_frame() -> pd.DataFrame:
    hours = pd.date_range("2025-01-01", periods=24 * 21, freq="h", tz="UTC")
    rows = []
    for station_index, station_id in enumerate(("11", "38")):
        for timestamp in hours:
            rows.append(
                {
                    "station_id": station_id,
                    "target_hour_utc": timestamp,
                    "target_hour_local": timestamp.tz_convert("Europe/Paris"),
                    "departures_count": (timestamp.hour + station_index) % 7,
                }
            )
    return pd.DataFrame(rows)

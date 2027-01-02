from __future__ import annotations

import pandas as pd
import pytest

from smart_mobility.features import add_lag_features
from smart_mobility.history import download_history, page_path, read_history


class FakeClient:
    """API simulée : ``size`` emprunts numérotés, une heure d'écart entre chacun."""

    def __init__(self, size: int):
        self.size = size
        self.calls: list[int] = []

    def fetch_page(self, limit: int, start_index: int) -> dict:
        self.calls.append(start_index)
        stop = min(start_index + limit, self.size)
        start = pd.Timestamp("2025-04-01", tz="UTC")
        return {
            "features": [
                {
                    "id": f"emprunt.{number}",
                    "properties": {
                        "id_emprunt": number,
                        "date_heure_debut": (start + pd.Timedelta(hours=number)).isoformat(),
                        "date_heure_arrivee": (start + pd.Timedelta(hours=number + 1)).isoformat(),
                        "id_station_depart": 11,
                        "id_station_arrivee": 38,
                    },
                }
                for number in range(start_index, stop)
            ]
        }


def test_download_is_complete_and_resumable(tmp_path):
    client = FakeClient(25)
    download_history(tmp_path, 25, page_size=10, client=client)
    assert read_history(tmp_path)["trip_id"].astype(int).tolist() == list(range(25))

    client.calls.clear()
    download_history(tmp_path, 25, page_size=10, client=client)
    assert client.calls == [20]  # seule la dernière page, incomplète, est redemandée
    assert len(read_history(tmp_path)) == 25


def test_last_page_is_completed_when_data_grows(tmp_path):
    download_history(tmp_path, 25, page_size=10, client=FakeClient(25))
    download_history(tmp_path, 40, page_size=10, client=FakeClient(40))
    assert len(read_history(tmp_path)) == 40
    assert page_path(tmp_path, 20).exists()


def test_workers_are_limited(tmp_path):
    with pytest.raises(ValueError, match="workers"):
        download_history(tmp_path, 10, workers=10, client=FakeClient(10))


def test_mean_of_four_weeks_uses_only_the_past(hourly_frame):
    hourly = hourly_frame.sort_values(["station_id", "target_hour_utc"]).reset_index(drop=True)
    hourly["departures_count"] = range(len(hourly))
    result = add_lag_features(hourly)
    row = result[result["station_id"] == "11"].iloc[400]
    value = row["departures_count"]
    assert row["mean_4_weeks"] == value - (168 + 336) / 2

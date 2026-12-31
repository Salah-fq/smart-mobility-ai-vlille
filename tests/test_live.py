from __future__ import annotations

from datetime import UTC, datetime

import pytest

from smart_mobility.live import append_snapshot, format_snapshot, parse_line


def payload(count: int) -> dict:
    return {
        "data": {
            "stations": [
                {
                    "station_id": str(number),
                    "num_bikes_available": number % 7,
                    "num_docks_available": 20,
                    "is_installed": True,
                    "is_renting": number != 3,
                    "is_returning": True,
                }
                for number in range(count, 0, -1)
            ]
        }
    }


def test_snapshot_round_trip(tmp_path):
    now = datetime(2026, 12, 31, 23, 53, 2, tzinfo=UTC)
    path = append_snapshot(tmp_path, format_snapshot(payload(250), now))
    append_snapshot(tmp_path, format_snapshot(payload(250), now))
    assert path.name == "2026-12-31.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    rows = parse_line(lines[0])
    assert len(rows) == 250
    assert rows[0]["station_id"] == "1" and rows[0]["collected_at_utc"] == now
    assert rows[9] == {
        "collected_at_utc": now,
        "station_id": "10",
        "bikes": 3,
        "docks": 20,
        "is_open": True,
    }
    assert not rows[2]["is_open"]


def test_truncated_answer_is_refused():
    with pytest.raises(ValueError, match="incomplète"):
        format_snapshot(payload(12), datetime.now(UTC))

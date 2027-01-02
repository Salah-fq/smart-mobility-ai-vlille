from __future__ import annotations

from datetime import UTC, datetime

import pytest

from smart_mobility.live import append_snapshot, format_snapshot, parse_line, snapshot_times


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


def test_runs_that_follow_each_other_leave_no_gap_and_no_duplicate():
    start = datetime(2027, 1, 2, 10, 3, tzinfo=UTC).timestamp()
    first = snapshot_times(start, minutes=300, every=10)
    assert len(first) == 30
    assert datetime.fromtimestamp(first[0], UTC).minute == 10
    # Le lancement suivant démarre quelques secondes après le dernier relevé.
    second = snapshot_times(first[-1] + 45, minutes=300, every=10)
    assert second[0] - first[-1] == 600

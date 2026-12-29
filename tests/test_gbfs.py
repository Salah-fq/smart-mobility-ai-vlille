from datetime import UTC, datetime

import pytest

from smart_mobility.sources.gbfs import GBFSError, parse_station_information, parse_station_status


def test_parse_station_information(gbfs_information_payload):
    frame = parse_station_information(gbfs_information_payload)
    assert frame.loc[0, "station_id"] == "11"
    assert frame.loc[0, "capacity"] == 30
    assert str(frame["source_last_updated"].dt.tz) == "UTC"


def test_parse_station_status_preserves_freshness(gbfs_status_payload):
    collected = datetime(2025, 1, 1, tzinfo=UTC)
    frame = parse_station_status(gbfs_status_payload, collected)
    assert frame.loc[0, "num_bikes_available"] == 7
    assert frame.loc[0, "collected_at_utc"].to_pydatetime() == collected


def test_parse_station_status_rejects_unknown_schema():
    with pytest.raises(GBFSError, match="data.stations"):
        parse_station_status({"data": {}})

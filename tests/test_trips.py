import pandas as pd

from smart_mobility.sources.trips import normalize_features, parse_source_time, valid_trips


def test_normalize_and_filter_abnormal_trip(trip_features):
    frame = normalize_features(trip_features)
    assert frame["trip_id"].tolist() == ["1", "2"]
    assert frame.loc[0, "start_station_id"] == "11"
    clean = valid_trips(frame)
    assert clean["trip_id"].tolist() == ["1"]


def test_deduplicate_by_trip_id(trip_features):
    frame = normalize_features([trip_features[0], trip_features[0]])
    assert len(frame) == 1


def test_source_time_is_local_despite_its_utc_suffix():
    summer, winter, autumn = parse_source_time(
        pd.Series(["2026-07-01T08:00:00Z", "2026-01-15T08:00:00Z", "2025-10-26T02:30:00Z"])
    )
    assert summer == pd.Timestamp("2026-07-01T06:00Z")
    assert winter == pd.Timestamp("2026-01-15T07:00Z")
    assert autumn == pd.Timestamp("2025-10-26T00:30Z")

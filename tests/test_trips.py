from smart_mobility.sources.trips import normalize_features, valid_trips


def test_normalize_and_filter_abnormal_trip(trip_features):
    frame = normalize_features(trip_features)
    assert frame["trip_id"].tolist() == ["1", "2"]
    assert frame.loc[0, "start_station_id"] == "11"
    clean = valid_trips(frame)
    assert clean["trip_id"].tolist() == ["1"]


def test_deduplicate_by_trip_id(trip_features):
    frame = normalize_features([trip_features[0], trip_features[0]])
    assert len(frame) == 1

from smart_mobility.sources.trips import normalize_features, valid_trips
from smart_mobility.storage import SQLiteStore, _nullable_bool


def test_trip_upsert_is_idempotent(tmp_path, trip_features):
    store = SQLiteStore(tmp_path / "test.sqlite")
    store.initialize()
    frame = valid_trips(normalize_features(trip_features))
    store.upsert_trips(frame, "2025-01-01T00:00:00+00:00")
    store.upsert_trips(frame, "2025-01-02T00:00:00+00:00")
    stored = store.read_trips()
    assert len(stored) == 1
    assert stored.loc[0, "trip_id"] == "1"


def test_missing_boolean_is_not_converted_to_true():
    assert _nullable_bool(None) is None
    assert _nullable_bool(float("nan")) is None
    assert _nullable_bool(True) == 1

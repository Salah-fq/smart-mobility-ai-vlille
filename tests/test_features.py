import numpy as np
import pandas as pd

from smart_mobility.features import (
    add_lag_features,
    aggregate_hourly_departures,
    build_supervised_dataset,
    complete_valid_hours,
    find_missing_days,
    find_missing_hours,
    mask_missing,
)


def test_aggregate_departures_counts_by_start_hour(trip_features):
    from smart_mobility.sources.trips import normalize_features

    frame = normalize_features(trip_features)
    hourly = aggregate_hourly_departures(frame)
    assert len(hourly) == 1
    assert hourly.loc[0, "departures_count"] == 2


def test_complete_valid_hours_excludes_partial_boundaries():
    hours = pd.to_datetime(["2025-01-01T00:00Z", "2025-01-01T03:00Z"])
    frame = pd.DataFrame(
        {"station_id": ["11", "11"], "target_hour_utc": hours, "departures_count": [1, 2]}
    )
    frame["target_hour_local"] = frame["target_hour_utc"].dt.tz_convert("Europe/Paris")
    result = complete_valid_hours(frame, ["11", "38"])
    assert set(result["target_hour_utc"].dt.hour) == {1, 2}
    assert len(result) == 4
    assert result["departures_count"].sum() == 0


def test_rolling_mean_uses_only_past_values(hourly_frame):
    station = hourly_frame.loc[hourly_frame["station_id"] == "11"].head(30)
    result = add_lag_features(station)
    expected = station["departures_count"].iloc[:24].mean()
    assert result["rolling_mean_24"].iloc[24] == expected
    assert result["lag_1"].iloc[1] == station["departures_count"].iloc[0]


GAP = pd.Timestamp("2025-01-10")


def local_day(frame):
    return frame["target_hour_local"].dt.tz_localize(None).dt.floor("D")


def with_near_empty_day(hourly_frame):
    frame = hourly_frame.copy()
    in_gap = local_day(frame) == GAP
    frame.loc[in_gap, "departures_count"] = 0
    frame.loc[in_gap & (frame["target_hour_utc"].dt.hour == 13), "departures_count"] = 1
    return frame


def test_near_empty_day_is_reported_missing(hourly_frame):
    assert find_missing_days(hourly_frame) == []
    assert find_missing_days(with_near_empty_day(hourly_frame)) == [GAP]


def test_day_without_any_row_is_reported_missing(hourly_frame):
    kept = hourly_frame.loc[local_day(hourly_frame) != GAP]
    assert find_missing_days(kept) == [GAP]


def test_quiet_day_and_truncated_edges_are_kept(hourly_frame):
    frame = hourly_frame.copy()
    quiet = local_day(frame) == GAP
    frame.loc[quiet, "departures_count"] = frame.loc[quiet, "departures_count"] // 2
    last_day = frame["target_hour_utc"].max().floor("D")
    frame = frame.loc[frame["target_hour_utc"] <= last_day + pd.Timedelta(hours=1)]
    assert find_missing_days(frame) == []


def test_missing_day_leaves_neither_rows_nor_false_zero_lags(hourly_frame):
    masked = mask_missing(with_near_empty_day(hourly_frame), [GAP])
    dataset = build_supervised_dataset(masked)
    days = local_day(dataset)
    assert GAP not in set(days)
    assert len(dataset) == len(hourly_frame) - 2 * 24
    assert dataset.loc[days == GAP + pd.Timedelta(days=1), "lag_24"].isna().all()
    assert dataset.loc[days == GAP + pd.Timedelta(days=7), "lag_168"].isna().all()
    assert np.issubdtype(dataset["departures_count"].dtype, np.integer)


def test_outage_of_a_few_hours_is_missing_but_one_quiet_hour_is_kept(hourly_frame):
    frame = hourly_frame.copy()
    frame["departures_count"] = 60
    assert find_missing_hours(frame) == []
    outage = pd.date_range("2025-01-10T09:00Z", periods=3, freq="h")
    quiet = pd.Timestamp("2025-01-15T09:00Z")
    frame.loc[frame["target_hour_utc"].isin([*outage, quiet]), "departures_count"] = 0
    assert find_missing_hours(frame) == list(outage)
    masked = mask_missing(frame, [], list(outage))
    assert masked["departures_count"].isna().sum() == 2 * 3

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from smart_mobility.calendars import daily_calendar, parse_school_breaks
from smart_mobility.network import FULL_FEATURES, NetworkData, count_departures

HOURS = pd.date_range("2025-10-01T00:00Z", periods=24 * 60, freq="h")


@pytest.fixture
def reference(tmp_path):
    (tmp_path / "public_holidays.csv").write_text("date,name\n2025-11-11,11 novembre\n")
    (tmp_path / "school_breaks.csv").write_text("start,end,name\n2025-10-18,2025-11-03,Toussaint\n")
    return tmp_path


@pytest.fixture
def hourly():
    frame = pd.MultiIndex.from_product([HOURS, ["a", "b"]]).to_frame(index=False)
    frame.columns = ["target_hour_utc", "station_id"]
    frame["departures_count"] = 1 + frame["target_hour_utc"].dt.hour % 5
    return frame


@pytest.fixture
def data(hourly, reference):
    weather = pd.DataFrame(
        {
            "target_hour_utc": HOURS,
            "temperature_2m": 10.0,
            "precipitation": 0.0,
            "wind_speed_10m": 5.0,
        }
    )
    stations = pd.DataFrame(
        {"station_id": ["a", "b"], "lat": 50.6, "lon": 3.0, "capacity": [20, 30]}
    )
    return NetworkData.build(count_departures(hourly), weather, stations, reference)


def test_calendar_marks_holidays_and_breaks(reference):
    days = pd.date_range("2025-10-17", "2025-11-18")
    calendar = daily_calendar(days, reference)
    assert calendar["is_holiday"].sum() == 1
    assert calendar.loc["2025-11-10", "holiday_tomorrow"] == 1
    assert calendar.loc["2025-11-18", "holiday_last_week"] == 1
    assert calendar.loc["2025-10-17", "is_school_break"] == 0
    assert calendar.loc["2025-11-02", "is_school_break"] == 1
    assert calendar.loc["2025-11-03", "is_school_break"] == 0


def test_school_breaks_use_local_days_and_skip_teachers():
    record = {
        "description": "Noël",
        "population": "-",
        "start_date": "2025-12-19T23:00:00+00:00",
        "end_date": "2026-01-04T23:00:00+00:00",
    }
    breaks = parse_school_breaks([record, {**record, "population": "Enseignants"}])
    assert breaks.to_numpy().tolist() == [["2025-12-20", "2026-01-05", "Noël"]]


def test_long_silence_is_a_closure_but_a_short_one_is_real(hourly):
    day = hourly["target_hour_utc"].dt.tz_convert("Europe/Paris").dt.strftime("%Y-%m-%d")
    closed = (hourly["station_id"] == "a") & day.between("2025-10-10", "2025-10-17")
    quiet = (hourly["station_id"] == "b") & day.between("2025-11-10", "2025-11-14")
    hourly.loc[closed | quiet, "departures_count"] = 0
    counts = count_departures(hourly)
    assert counts["a"].isna().sum() == 8 * 24
    assert counts["b"].isna().sum() == 0
    assert (counts["b"] == 0).sum() == 5 * 24


def test_features_never_see_the_target_or_the_future(data, reference):
    cut = 24 * 40
    before = data.by_cell
    changed = data.counts.copy()
    changed.iloc[cut:] = 999
    weather = pd.DataFrame({"target_hour_utc": HOURS}).assign(
        temperature_2m=10.0, precipitation=0.0, wind_speed_10m=5.0
    )
    stations = pd.DataFrame({"station_id": ["a", "b"], "lat": 50.6, "lon": 3.0, "capacity": 20})
    after = NetworkData.build(changed, weather, stations, reference).by_cell
    for name, values in before.items():
        np.testing.assert_array_equal(values[: cut + 1], after[name][: cut + 1], err_msg=name)


def test_matrix_matches_the_tables(data):
    end = HOURS[24 * 45]
    cells = data.cells(HOURS[24 * 40], end)
    mean = data.station_mean(HOURS[24 * 40])
    matrix = data.matrix(cells, FULL_FEATURES, mean)
    assert matrix.shape == (5 * 24 * 2, len(FULL_FEATURES))
    assert (data.counts.index[cells[0]] < end).all()
    position = FULL_FEATURES.index("lag_24")
    row, column = cells[0][7], cells[1][7]
    assert matrix[7, position] == data.counts.iloc[row - 24, column]
    assert matrix[7, FULL_FEATURES.index("capacity")] == [20, 30][column]

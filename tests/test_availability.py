from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from smart_mobility.availability import (
    RateByLevel,
    brier,
    build_examples,
    coverage,
    no_change,
    read_snapshots,
)

START = pd.Timestamp("2027-01-04T10:00Z")


def snapshots(bikes: dict[int, int], closed: tuple[int, ...] = ()) -> pd.DataFrame:
    """Une station de dix places ; ``bikes`` donne le nombre de vélos par minute écoulée."""

    return pd.DataFrame(
        [
            {
                "slot": START + pd.Timedelta(minutes=minute),
                "station_id": "1",
                "bikes": count,
                "docks": 10 - count,
                "is_open": minute not in closed,
            }
            for minute, count in bikes.items()
        ]
    )


def test_files_are_read_by_ten_minute_slot(tmp_path):
    (tmp_path / "2027-01-04.csv").write_text(
        "2027-01-04T10:00:07Z,1:3:7:1 2:0:5:0\n2027-01-04T10:02:00Z,1:9:1:1\n"
        "2027-01-04T10:09:58Z,1:4:6:1\n"
    )
    frame = read_snapshots(tmp_path)
    assert len(frame) == 3
    one = frame[frame["station_id"] == "1"]
    assert one["bikes"].tolist() == [3, 4]
    assert one["slot"].tolist() == [START, START + pd.Timedelta(minutes=10)]
    assert read_snapshots(tmp_path / "missing").empty


def test_target_is_the_state_one_hour_later():
    examples = build_examples(snapshots({0: 2, 10: 1, 60: 0, 70: 10}))
    assert examples["bikes"].tolist() == [2, 1]
    assert examples["will_be_empty"].tolist() == [True, False]
    assert examples["will_be_full"].tolist() == [False, True]
    assert np.isnan(examples["change_10"][0]) and examples["change_10"][1] == -1
    # 10 h UTC + 1 h = 12 h à Lille en hiver.
    assert examples["target_hour"][0] == 12


def test_gaps_and_closed_stations_give_no_example():
    assert build_examples(snapshots({0: 2, 50: 0, 80: 0})).empty
    assert build_examples(snapshots({0: 2, 60: 0}, closed=(60,))).empty
    assert build_examples(snapshots({0: 0, 60: 0}, closed=(0,))).empty


def test_features_do_not_change_with_the_future():
    known = {minute: 5 for minute in range(0, 130, 10)}
    changed = {minute: (5 if minute <= 60 else 0) for minute in known}
    before, after = (build_examples(snapshots(values)) for values in (known, changed))
    features = [name for name in before if not name.startswith("will_be")]
    pd.testing.assert_frame_equal(before.loc[:6, features], after.loc[:6, features])
    assert not before["will_be_empty"].any() and after["will_be_empty"].any()


def test_references_and_score():
    examples = pd.DataFrame(
        {
            "bikes": [0] * 100 + [1] * 100,
            "is_empty": [True] * 100 + [False] * 100,
            "will_be_empty": [True] * 80 + [False] * 20 + [True] * 30 + [False] * 70,
        }
    )
    outcome = examples["will_be_empty"].to_numpy()
    assert brier(outcome, no_change(examples, "empty")) == pytest.approx(0.25)
    rate = RateByLevel("empty").fit(examples)
    assert rate.rates[0] == pytest.approx((80 + 20 * 0.55) / 120)
    assert brier(outcome, rate.predict(examples)) < 0.25
    unseen = pd.DataFrame({"bikes": [7]})
    assert rate.predict(unseen)[0] == pytest.approx(0.55)


def test_coverage_counts_missing_snapshots():
    frame = snapshots({0: 2, 10: 2, 60: 2})
    result = coverage(frame, build_examples(frame), START)
    assert (result["received"], result["expected"]) == (3, 7)
    assert result["usable_days"] == round(1 / 144, 2)

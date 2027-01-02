from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from smart_mobility.availability import build_examples
from smart_mobility.scoreboard import build_scoreboard, reduction, score_days, summarize

START = pd.Timestamp("2027-01-04T00:00Z")


def snapshots(days: float, seed: int = 0) -> pd.DataFrame:
    """Données simulées : deux stations de dix places, tirées au hasard."""

    slots = pd.date_range(START, periods=int(days * 144), freq="10min")
    random = np.random.default_rng(seed)
    parts = []
    for station in ("1", "2"):
        bikes = random.integers(0, 11, len(slots))
        parts.append(
            pd.DataFrame(
                {
                    "slot": slots,
                    "station_id": station,
                    "collected_at_utc": slots,
                    "bikes": bikes,
                    "docks": 10 - bikes,
                    "is_open": True,
                }
            )
        )
    return pd.concat(parts, ignore_index=True)


def test_second_method_waits_for_a_full_day_of_results():
    rows = score_days(build_examples(snapshots(4)))
    # Au matin du deuxième jour, la dernière heure du premier n'a pas encore de résultat.
    assert [row["empty"]["all"]["past_rate"] is None for row in rows] == [True, True, False, False]
    assert rows[0]["slots"] == 144 and rows[0]["empty"]["all"]["n"] == 288


def test_a_day_is_never_scored_with_its_own_results():
    frame = snapshots(4)
    changed = frame.copy()
    last_day = changed["slot"] >= START + pd.Timedelta(days=3)
    changed.loc[last_day, ["bikes", "docks"]] = [0, 10]
    before, after = (score_days(build_examples(data)) for data in (frame, changed))
    # Seuls les résultats de la dernière heure du troisième jour dépendent du quatrième.
    examples = build_examples(frame)
    limit = START + pd.Timedelta(days=3) - pd.Timedelta(hours=1)
    safe = score_days(examples[examples["slot"] < limit])
    changed_examples = build_examples(changed)
    assert score_days(changed_examples[changed_examples["slot"] < limit]) == safe
    assert before[:2] == after[:2] and before[3] != after[3]


def test_useful_cases_leave_out_stations_already_empty():
    frame = snapshots(1)
    examples = build_examples(frame)
    row = score_days(examples)[0]["empty"]
    assert row["useful"]["n"] == int((examples["bikes"] > 0).sum())
    # « Rien ne change » rate par construction toute station qui se vide : une erreur chacune.
    assert row["useful"]["no_change"] == row["useful"]["events"]


def test_methods_are_compared_on_the_same_days():
    rows = score_days(build_examples(snapshots(4)))
    assert summarize([]) is None
    early = summarize(rows[:2])
    assert early["days"] == 2 and early["empty"]["all"]["past_rate"] is None
    full = summarize(rows)
    assert full["from"] == "2027-01-06" and full["days"] == 2
    cells = [row["empty"]["all"] for row in rows[2:]]
    assert full["empty"]["all"]["no_change"] == pytest.approx(
        sum(cell["no_change"] for cell in cells) / sum(cell["n"] for cell in cells)
    )


def test_interval_needs_seven_days_and_contains_the_estimate():
    rows = score_days(build_examples(snapshots(10)))[2:]
    assert reduction(rows[:6], "empty", "all")["low"] is None
    result = reduction(rows, "empty", "all")
    assert result["low"] < result["value"] < result["high"]
    # Sur des tirages au hasard, une fréquence apprise bat forcément « rien ne change ».
    assert result["low"] > 0


def test_board_without_any_result_yet():
    frame = snapshots(0.03)
    board = build_scoreboard(frame, build_examples(frame), START, START)
    assert board["summary"] is None and board["days"] == []
    assert (board["received"], board["expected"]) == (4, 4)

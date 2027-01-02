from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from smart_mobility.availability import HORIZON
from smart_mobility.live_model import (
    CANDIDATES,
    FULL,
    Periods,
    add_features,
    beats_references,
    evaluate,
    predict_all,
)

START = pd.Timestamp("2027-01-04T00:00Z")


def load_script(name: str):
    path = Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_examples(days: int = 10, stations: int = 30, hour_matters: bool = False) -> pd.DataFrame:
    """Exemples simulés dont le résultat dépend du nombre de vélos et, au choix, de l'heure."""

    random = np.random.default_rng(3)
    slots = pd.date_range(START, periods=days * 144, freq="10min")
    frame = pd.DataFrame(
        {
            "slot": np.repeat(slots, stations),
            "station_id": np.tile(np.arange(stations).astype(str), len(slots)),
            "bikes": random.integers(0, 15, len(slots) * stations),
        }
    )
    frame["docks"] = 14 - frame["bikes"]
    for column in ("change_10", "change_30", "change_60", "bikes_day_before_target"):
        frame[column] = random.integers(-3, 4, len(frame))
    frame["docks_day_before_target"] = np.nan
    frame["target_hour"] = ((frame["slot"] + HORIZON).dt.hour).astype(float)
    frame["target_day_of_week"] = (frame["slot"] + HORIZON).dt.day_of_week
    chance = 0.6 * np.exp(-frame["bikes"] / 3)
    if hour_matters:
        chance = np.where(frame["target_hour"] < 12, chance * 1.6, chance * 0.1)
    for name in ("empty", "full"):
        frame[f"is_{name}"] = frame["bikes" if name == "empty" else "docks"] == 0
        frame[f"will_be_{name}"] = random.random(len(frame)) < chance
    places = pd.DataFrame({"id": np.arange(stations).astype(str), "lat": 50.6, "lon": 3.0})
    return add_features(frame, places)


def test_periods_follow_time_and_leave_one_hour_between_them():
    examples = make_examples()
    periods = Periods.from_examples(examples)
    train, validation, test = (
        part(examples) for part in (periods.train, periods.validation, periods.test)
    )
    # Le dernier résultat appris est connu avant le premier instant à prévoir.
    assert (train["slot"] + HORIZON).max() < validation["slot"].min()
    assert (validation["slot"] + HORIZON).max() < test["slot"].min()
    assert (periods.before_test(examples)["slot"] + HORIZON).max() < test["slot"].min()
    assert test["slot"].nunique() == 288 and test["slot"].max() == examples["slot"].max()


def test_future_columns_are_never_given_to_a_model():
    for features, params in CANDIDATES.values():
        assert not [name for name in features if name.startswith(("will_be", "is_"))]
        assert params["early_stopping"] is False
    assert set(FULL) <= set(make_examples(days=1))


def test_changing_the_test_results_does_not_change_the_predictions():
    examples = make_examples()
    periods = Periods.from_examples(examples)
    changed = examples.copy()
    late = changed["slot"] >= periods.test_start
    changed.loc[late, "will_be_empty"] = ~changed.loc[late, "will_be_empty"]
    first, second = (
        predict_all(periods.before_test(data), periods.test(data), "empty", "state")
        for data in (examples, changed)
    )
    for name in first:
        np.testing.assert_array_equal(first[name], second[name])


@pytest.mark.parametrize("hour_matters", [False, True])
def test_model_wins_only_when_there_is_something_to_learn(hour_matters):
    examples = make_examples(hour_matters=hour_matters)
    periods = Periods.from_examples(examples)
    future = periods.test(examples)
    predictions = predict_all(periods.before_test(examples), future, "empty", "state")
    result = evaluate(future, "empty", predictions)
    gain = result["all"]["gain"]["past_rate"]
    if hour_matters:
        assert beats_references(result) and gain["interval"][0] > 0.05
    else:
        # Seul le nombre de vélos compte : la fréquence passée est déjà la bonne réponse.
        assert gain["value"] < 0.005


def test_publication_needs_to_beat_both_references():
    def result(model):
        return {"all": {"brier": {"no_change": 0.03, "past_rate": 0.02, "model": model}}}

    assert beats_references(result(0.019))
    assert not beats_references(result(0.02)) and not beats_references(result(0.025))


def test_choice_and_final_test_run_only_once(tmp_path, monkeypatch):
    script = load_script("train_live")
    monkeypatch.setattr(script, "CANDIDATES", {"state": CANDIDATES["state"]})
    examples = make_examples(days=5, stations=10)
    with pytest.raises(SystemExit, match="trop tôt"):
        script.validate(examples, 20.9, tmp_path, False)
    with pytest.raises(SystemExit, match="validation"):
        script.final_test(examples, tmp_path, False)
    script.validate(examples, 21.0, tmp_path, False)
    with pytest.raises(SystemExit, match="déjà fait"):
        script.validate(examples, 21.0, tmp_path, False)
    # Des relevés arrivés après le choix n'entrent pas dans le test.
    later = examples.assign(slot=examples["slot"] + pd.Timedelta(days=5))
    script.final_test(pd.concat([examples, later]), tmp_path, False)
    saved = json.loads((tmp_path / "live_test.json").read_text("utf-8"))
    assert saved["results"]["empty"]["all"]["n"] == 144 * 10
    with pytest.raises(SystemExit, match="déjà été lancé"):
        script.final_test(examples, tmp_path, False)


def test_simulated_snapshots_use_the_real_format(tmp_path, monkeypatch):
    from smart_mobility.availability import build_examples, read_snapshots

    output = tmp_path / "data"
    monkeypatch.setattr("sys.argv", ["simulate", "--output", str(output), "--days", "1"])
    load_script("simulate_live").main()
    assert (output / "SIMULATED").exists()
    snapshots = read_snapshots(output)
    assert snapshots["slot"].nunique() == 144 and (snapshots["bikes"] >= 0).all()
    assert len(build_examples(snapshots)) > 30000

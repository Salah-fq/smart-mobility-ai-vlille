from smart_mobility.evaluate import chronological_split, regression_metrics
from smart_mobility.features import build_supervised_dataset


def test_chronological_split_has_no_overlap(hourly_frame):
    dataset = build_supervised_dataset(hourly_frame)
    split = chronological_split(dataset)
    assert split.train["target_hour_utc"].max() < split.validation["target_hour_utc"].min()
    assert split.validation["target_hour_utc"].max() < split.test["target_hour_utc"].min()


def test_metrics_are_in_departures_per_hour():
    metrics = regression_metrics([0, 2], [-1, 4])
    assert metrics["mae"] == 1.0
    assert metrics["rmse"] > metrics["mae"]

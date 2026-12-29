from smart_mobility.features import build_supervised_dataset
from smart_mobility.train import TrainingConfig, train_and_evaluate


def test_small_training_pipeline(tmp_path, hourly_frame):
    dataset = build_supervised_dataset(hourly_frame)
    report = train_and_evaluate(
        dataset,
        tmp_path / "models",
        tmp_path / "reports" / "metrics.json",
        TrainingConfig(random_forest_trees=3),
        "synthetic-test-only",
    )
    assert "naive_weekly" in report["models"]
    assert "random_forest_calendar" in report["models"]
    assert "hist_gradient_boosting_enriched" in report["models"]
    assert (tmp_path / "reports" / "metrics.json").exists()

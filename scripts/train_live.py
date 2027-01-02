"""Entraîne la prévision à une heure : validation, puis test final lancé une seule fois.

``validation`` fixe les dates et choisit un candidat par question. ``test`` relit ce choix.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from smart_mobility.availability import TARGETS, brier, build_examples, coverage, read_snapshots
from smart_mobility.config import settings
from smart_mobility.live_model import (
    CANDIDATES,
    Periods,
    add_features,
    beats_references,
    evaluate,
    fit_model,
    predict_all,
    predict_model,
)
from smart_mobility.scoreboard import CONTINUOUS_SINCE, NEEDED_DAYS

SIMULATED = "SIMULATED"


def load(directory: Path) -> tuple[pd.DataFrame, float]:
    snapshots = read_snapshots(directory)
    if snapshots.empty:
        raise SystemExit("Aucun relevé. Lancez d'abord scripts/fetch_live.py.")
    examples = build_examples(snapshots)
    usable = coverage(snapshots, examples, CONTINUOUS_SINCE)["usable_days"]
    stations = pd.read_json(settings.project_root / "site/stations.json", dtype={"id": str})
    return add_features(examples, stations), usable


def read_choice(path: Path) -> tuple[dict, Periods]:
    choice = json.loads(path.read_text("utf-8"))
    return choice, Periods(**{name: pd.Timestamp(t) for name, t in choice["periods"].items()})


def write(path: Path, content: dict) -> None:
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")


def validate(examples: pd.DataFrame, usable: float, reports: Path, simulated: bool) -> None:
    path = reports / "live_choice.json"
    if path.exists():
        raise SystemExit("Le choix est déjà fait ; ses dates et ses candidats ne changent plus.")
    if usable < NEEDED_DAYS:
        raise SystemExit(f"{usable} jour utilisable sur {NEEDED_DAYS} : il est trop tôt.")
    periods = Periods.from_examples(examples)
    past, future = periods.train(examples), periods.validation(examples)
    chosen, scores = {}, {}
    for target in TARGETS:
        outcome = future[f"will_be_{target}"].to_numpy()
        scores[target] = {}
        for name in CANDIDATES:
            started = time.time()
            model = fit_model(past, target, name)
            scores[target][name] = brier(outcome, predict_model(model, future, name))
            print(target, name, round(scores[target][name], 5), f"{time.time() - started:.0f} s")
        chosen[target] = min(scores[target], key=scores[target].get)
    write(
        path,
        {
            "simulated": simulated,
            "usable_days": usable,
            "periods": {name: t.isoformat() for name, t in vars(periods).items()},
            "examples": {"train": len(past), "validation": len(future)},
            "validation_brier": scores,
            "chosen": chosen,
        },
    )
    print("Choix :", chosen)


def final_test(examples: pd.DataFrame, reports: Path, simulated: bool) -> None:
    path, choice_path = reports / "live_test.json", reports / "live_choice.json"
    if path.exists():
        raise SystemExit("Le test final a déjà été lancé ; son résultat n'est pas remplacé.")
    if not choice_path.exists():
        raise SystemExit("Lancez d'abord l'étape validation.")
    choice, periods = read_choice(choice_path)
    past, future = periods.before_test(examples), periods.test(examples)
    results = {}
    for target in TARGETS:
        predictions = predict_all(past, future, target, choice["chosen"][target])
        results[target] = evaluate(future, target, predictions)
        results[target]["publish_model"] = beats_references(results[target])
    write(path, {"simulated": simulated, "chosen": choice["chosen"], "results": results})
    print(path.read_text("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Entraîner la prévision à une heure.")
    parser.add_argument("stage", choices=("validation", "test"))
    parser.add_argument("--snapshots", type=Path, default=settings.raw_dir / "live")
    parser.add_argument("--reports", type=Path, default=settings.reports_dir)
    args = parser.parse_args()
    simulated = (args.snapshots / SIMULATED).exists()
    if simulated and args.reports.resolve() == settings.reports_dir.resolve():
        raise SystemExit("Des données simulées ne vont pas avec les vrais résultats : --reports.")
    args.reports.mkdir(parents=True, exist_ok=True)
    examples, usable = load(args.snapshots)
    if args.stage == "validation":
        validate(examples, usable, args.reports, simulated)
    else:
        final_test(examples, args.reports, simulated)


if __name__ == "__main__":
    main()

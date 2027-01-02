"""État de la collecte et score de la référence « rien ne change » sur les relevés reçus."""

from __future__ import annotations

import json

import pandas as pd

from smart_mobility.availability import (
    TARGETS,
    brier,
    build_examples,
    coverage,
    no_change,
    read_snapshots,
)
from smart_mobility.config import settings

# Début de la collecte en continu ; avant, GitHub ne lançait qu'un relevé toutes les 4 à 11 h.
CONTINUOUS_SINCE = pd.Timestamp("2027-01-02T10:00Z")
NEEDED_DAYS = 21


def main() -> None:
    snapshots = read_snapshots(settings.raw_dir / "live")
    if snapshots.empty:
        raise SystemExit("Aucun relevé. Lancez d'abord scripts/fetch_live.py.")
    examples = build_examples(snapshots)
    report = {
        "collection": {
            **coverage(snapshots, examples, CONTINUOUS_SINCE),
            "needed_days": NEEDED_DAYS,
        },
        "examples": len(examples),
    }
    if len(examples):
        for name in TARGETS:
            outcome = examples[f"will_be_{name}"]
            report[name] = {
                "events": int(outcome.sum()),
                "brier_no_change": round(brier(outcome, no_change(examples, name)), 5),
            }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

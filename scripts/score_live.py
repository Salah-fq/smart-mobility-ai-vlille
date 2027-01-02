"""Note les méthodes simples sur les relevés reçus et écrit le fichier lu par le tableau de score."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from smart_mobility.availability import build_examples, read_snapshots
from smart_mobility.config import settings
from smart_mobility.scoreboard import CONTINUOUS_SINCE, build_scoreboard


def main() -> None:
    parser = argparse.ArgumentParser(description="Calculer le tableau de score.")
    parser.add_argument("--snapshots", type=Path, default=settings.raw_dir / "live")
    parser.add_argument("--output", type=Path, default=Path("site/scores.json"))
    args = parser.parse_args()
    snapshots = read_snapshots(args.snapshots)
    if snapshots.empty:
        raise SystemExit("Aucun relevé. Lancez d'abord scripts/fetch_live.py.")
    board = build_scoreboard(
        snapshots, build_examples(snapshots), pd.Timestamp.now(tz="UTC"), CONTINUOUS_SINCE
    )
    args.output.write_text(json.dumps(board, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print(
        f"{board['usable_days']} jour utilisable, {len(board['days'])} jour noté -> {args.output}"
    )


if __name__ == "__main__":
    main()

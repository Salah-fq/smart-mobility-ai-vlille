"""Ajoute un relevé réel des vélos disponibles. Lancé par GitHub Actions, utilisable à la main."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from smart_mobility.live import append_snapshot, fetch_status, format_snapshot  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Relever les vélos disponibles.")
    parser.add_argument("--output", type=Path, required=True, help="Dossier des relevés")
    args = parser.parse_args()
    payload = fetch_status()
    line = format_snapshot(payload, datetime.now(UTC))
    path = append_snapshot(args.output, line)
    print(f"{line[:20]} : {line.count(':1 ') + line.endswith(':1')} stations ouvertes -> {path}")


if __name__ == "__main__":
    main()

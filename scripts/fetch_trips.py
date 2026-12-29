"""Télécharge une tranche explicite des emprunts dans SQLite."""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict

from smart_mobility.config import settings
from smart_mobility.ingestion import ingest_trips
from smart_mobility.utils import utc_now_iso


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Récupérer des emprunts V'Lille via OGC API Features (maximum explicite)."
    )
    parser.add_argument("--max-records", type=int, default=10_000)
    parser.add_argument("--page-size", type=int, default=5_000)
    parser.add_argument(
        "--start-index", type=int, default=0, help="Offset OGC pour reprendre une extraction"
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = ingest_trips(args.max_records, args.page_size, args.start_index)
    report = {
        "completed_at_utc": utc_now_iso(),
        "start_index": args.start_index,
        "page_size": args.page_size,
        **asdict(result),
    }
    settings.ensure_directories()
    (settings.reports_dir / "ingestion.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Télécharge tout l'historique publié des emprunts, page par page et de façon reprenable."""

from __future__ import annotations

import argparse
import json
import logging

from smart_mobility.config import settings
from smart_mobility.history import PAGE_SIZE, download_history
from smart_mobility.sources.trips import TripsClient
from smart_mobility.utils import utc_now_iso


def main() -> None:
    parser = argparse.ArgumentParser(description="Télécharger l'historique long des emprunts.")
    parser.add_argument("--max-records", type=int, help="Par défaut : tout ce que l'API annonce")
    parser.add_argument("--workers", type=int, default=2, choices=(1, 2, 3))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings.ensure_directories()

    client = TripsClient(timeout=max(settings.http_timeout, 90))
    announced = int(client.fetch_page(limit=1)["numberMatched"])
    total = min(announced, args.max_records) if args.max_records else announced
    result = download_history(settings.history_dir, total, PAGE_SIZE, args.workers, client)
    report = {"completed_at_utc": utc_now_iso(), "announced": announced, "target": total, **result}
    (settings.reports_dir / "history.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

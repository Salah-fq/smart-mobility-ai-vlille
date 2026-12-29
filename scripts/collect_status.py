"""Collecte ponctuelle GBFS ; peut être appelée par le Planificateur de tâches Windows."""

from __future__ import annotations

import argparse
import json

from smart_mobility.config import settings
from smart_mobility.ingestion import collect_current_status


def main() -> None:
    parser = argparse.ArgumentParser(description="Collecter et archiver l'instantané GBFS actuel.")
    parser.parse_args()
    settings.ensure_directories()
    frame, changes = collect_current_status()
    latest_path = settings.raw_dir / "stations_latest.parquet"
    frame.to_parquet(latest_path, index=False)
    print(
        json.dumps(
            {
                "stations_received": len(frame),
                "stations_with_status": int(frame["last_reported"].notna().sum()),
                "stations_without_status": int(frame["last_reported"].isna().sum()),
                "database_changes": changes,
                "snapshot": str(latest_path),
                "collected_at_utc": frame["collected_at_utc"].max().isoformat(),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

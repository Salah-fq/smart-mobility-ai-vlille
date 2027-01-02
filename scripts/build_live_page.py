"""Prépare les données de la carte : dernier relevé, dernières 24 heures et état de la collecte."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from smart_mobility.availability import (
    HORIZON,
    SLOT,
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


def page_data(snapshots: pd.DataFrame, stations: pd.DataFrame) -> dict:
    last = snapshots["slot"].max()
    slots = pd.date_range(last - pd.Timedelta(hours=24), last, freq=SLOT)
    opened = snapshots[snapshots["is_open"]]
    history = opened.pivot(index="slot", columns="station_id", values="bikes").reindex(slots)
    now = snapshots[snapshots["slot"] == last].set_index("station_id")
    info = stations.assign(station_id=stations["station_id"].astype(str)).set_index("station_id")
    items = []
    for station_id, row in now.join(info[["name", "lat", "lon"]], how="inner").iterrows():
        past = history[station_id] if station_id in history else pd.Series(index=slots)
        items.append(
            {
                "id": station_id,
                "name": row["name"],
                "lat": round(row["lat"], 6),
                "lon": round(row["lon"], 6),
                "bikes": int(row["bikes"]),
                "docks": int(row["docks"]),
                "open": bool(row["is_open"]),
                "history": [None if pd.isna(value) else int(value) for value in past],
            }
        )
    examples = build_examples(snapshots)
    reference = {
        name: {
            "events": int(examples[f"will_be_{name}"].sum()),
            "brier": round(brier(examples[f"will_be_{name}"], no_change(examples, name)), 5),
        }
        for name in TARGETS
        if len(examples)
    }
    return {
        "collected_at_utc": now["collected_at_utc"].max().isoformat(),
        "slot_minutes": int(SLOT / pd.Timedelta(minutes=1)),
        "horizon_minutes": int(HORIZON / pd.Timedelta(minutes=1)),
        "collection": {
            **coverage(snapshots, examples, CONTINUOUS_SINCE),
            "needed_days": NEEDED_DAYS,
        },
        "reference_no_change": {"examples": len(examples), **reference},
        "stations": items,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Préparer les données de la carte.")
    parser.add_argument("--snapshots", type=Path, default=settings.raw_dir / "live")
    parser.add_argument("--output", type=Path, default=Path("site/data/live.json"))
    args = parser.parse_args()
    snapshots = read_snapshots(args.snapshots)
    if snapshots.empty:
        raise SystemExit("Aucun relevé. Lancez d'abord scripts/fetch_live.py.")
    data = page_data(snapshots, pd.read_parquet(settings.raw_dir / "stations_latest.parquet"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8"
    )
    print(json.dumps({key: value for key, value in data.items() if key != "stations"}, indent=2))
    print(len(data["stations"]), "stations ->", args.output)


if __name__ == "__main__":
    main()

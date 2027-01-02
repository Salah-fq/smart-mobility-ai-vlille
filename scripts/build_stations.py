"""Met à jour la liste des stations utilisée par la carte (nom et position)."""

from __future__ import annotations

import json
from pathlib import Path

from smart_mobility.ingestion import collect_current_status


def main() -> None:
    frame, _ = collect_current_status()
    frame = frame.assign(station_id=frame["station_id"].astype(str))
    frame = frame.sort_values("station_id", key=lambda ids: ids.astype(int))
    lines = [
        json.dumps(
            {
                "id": row.station_id,
                "name": name,
                "lat": round(row.lat, 6),
                "lon": round(row.lon, 6),
            },
            ensure_ascii=False,
        )
        for name, row in zip(frame["name"], frame.itertuples(), strict=True)
    ]
    path = Path("site/stations.json")
    path.write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8", newline="\n")
    print(len(lines), "stations ->", path)


if __name__ == "__main__":
    main()

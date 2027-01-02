"""Relevés des vélos disponibles, une ligne de texte par relevé et un fichier par jour UTC.

Une ligne : ``instant_utc,station:vélos:places:état station:vélos:places:état …`` où l'état vaut 1
si la station loue et reprend des vélos, 0 sinon. Ajouter une ligne en fin de fichier garde
l'historique Git léger. Ce module n'utilise que la bibliothèque standard : la collecte planifiée
n'a rien à installer.
"""

from __future__ import annotations

import json
import math
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

STATUS_URL = "https://media.ilevia.fr/opendata/station_status.json"
MIN_STATIONS = 200


def snapshot_times(start: float, minutes: float, every: float) -> list[float]:
    """Instants des relevés, calés sur l'horloge (:00, :10, :20…), de ``start`` à la fin prévue."""

    step = every * 60
    first = math.ceil(start / step)
    last = math.ceil((start + minutes * 60) / step)
    return [number * step for number in range(first, last)]


def fetch_status(url: str = STATUS_URL, attempts: int = 3) -> dict[str, Any]:
    """Interroge le flux officiel, avec quelques reprises en cas de coupure."""

    request = urllib.request.Request(url, headers={"User-Agent": "gbfs-collector/1.0"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.load(response)
        except (OSError, ValueError):
            if attempt == attempts - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError("inatteignable")


def format_snapshot(payload: dict[str, Any], collected_at: datetime) -> str:
    """Convertit une réponse GBFS en une ligne ; refuse une réponse manifestement tronquée."""

    stations = payload["data"]["stations"]
    if len(stations) < MIN_STATIONS:
        raise ValueError(f"Réponse incomplète : {len(stations)} stations")
    cells = []
    for station in sorted(stations, key=lambda item: int(item["station_id"])):
        is_open = all(station.get(flag) for flag in ("is_installed", "is_renting", "is_returning"))
        cells.append(
            f"{station['station_id']}:{int(station['num_bikes_available'])}"
            f":{int(station['num_docks_available'])}:{int(is_open)}"
        )
    instant = collected_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"{instant},{' '.join(cells)}"


def append_snapshot(directory: Path, line: str) -> Path:
    """Ajoute le relevé au fichier de son jour."""

    path = directory / f"{line[:10]}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(line + "\n")
    return path


def parse_line(line: str) -> list[dict[str, Any]]:
    """Relit une ligne : une entrée par station."""

    instant, cells = line.strip().split(",", 1)
    collected_at = datetime.strptime(instant, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    rows = []
    for cell in cells.split(" "):
        station_id, bikes, docks, is_open = cell.split(":")
        rows.append(
            {
                "collected_at_utc": collected_at,
                "station_id": station_id,
                "bikes": int(bikes),
                "docks": int(docks),
                "is_open": is_open == "1",
            }
        )
    return rows

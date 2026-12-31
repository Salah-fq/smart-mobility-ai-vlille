"""Historique long des emprunts : une page de l'API par fichier Parquet compact.

SQLite convient à une petite tranche, mais 5 millions de trajets y pèseraient plus d'un Go. Ici,
seules les colonnes utiles à la demande horaire sont gardées. Une page déjà complète n'est pas
redemandée : relancer le script reprend donc là où il s'était arrêté.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from smart_mobility.sources.trips import TripsClient, normalize_features

LOGGER = logging.getLogger(__name__)
PAGE_SIZE = 10_000
COLUMNS = ["trip_id", "started_at_utc", "start_station_id", "duration_minutes"]


def page_path(directory: Path, offset: int) -> Path:
    return directory / f"page_{offset:09d}.parquet"


def download_page(client: TripsClient, directory: Path, offset: int, page_size: int) -> int:
    """Télécharge une page et l'écrit d'un bloc ; renvoie le nombre de lignes reçues."""

    features = client.fetch_page(limit=page_size, start_index=offset)["features"]
    if not features:
        return 0
    frame = normalize_features(features)[COLUMNS]
    target = page_path(directory, offset)
    temporary = target.with_suffix(".tmp")
    frame.to_parquet(temporary, index=False, compression="zstd")
    if len(features) == page_size:
        temporary.replace(target)
    else:  # dernière page, encore incomplète : à redemander au prochain lancement
        temporary.replace(target.with_name(f"partial_{offset:09d}.parquet"))
    return len(features)


def download_history(
    directory: Path,
    total: int,
    page_size: int = PAGE_SIZE,
    workers: int = 2,
    client: TripsClient | None = None,
) -> dict[str, int]:
    """Télécharge les pages manquantes jusqu'à ``total`` lignes, avec peu de requêtes à la fois."""

    if not 1 <= workers <= 3:
        raise ValueError("workers doit rester entre 1 et 3 pour ménager l'API publique")
    source = client or TripsClient()
    directory.mkdir(parents=True, exist_ok=True)
    for partial in directory.glob("partial_*.parquet"):
        partial.unlink()
    offsets = [
        offset for offset in range(0, total, page_size) if not page_path(directory, offset).exists()
    ]
    received = 0
    with ThreadPoolExecutor(workers) as pool:
        counts: Iterable[int] = pool.map(
            lambda offset: download_page(source, directory, offset, page_size), offsets
        )
        for index, count in enumerate(counts, start=1):
            received += count
            if index % 20 == 0 or index == len(offsets):
                LOGGER.info("Pages téléchargées : %s/%s", index, len(offsets))
    return {"pages_requested": len(offsets), "rows_received": received}


def read_history(directory: Path) -> pd.DataFrame:
    """Relit toutes les pages et retire les trajets vus deux fois."""

    files = sorted(directory.glob("*.parquet"))
    if not files:
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.concat((pd.read_parquet(path) for path in files), ignore_index=True)
    return frame.drop_duplicates("trip_id", keep="last").reset_index(drop=True)

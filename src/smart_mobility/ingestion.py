"""Orchestration de l'ingestion, sans recopier la logique dans les scripts."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import pandas as pd

from smart_mobility.config import settings
from smart_mobility.sources.gbfs import GBFSClient
from smart_mobility.sources.trips import TripsClient, normalize_features, valid_trips
from smart_mobility.storage import SQLiteStore
from smart_mobility.utils import utc_now_iso

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestionResult:
    requested: int
    received: int
    valid: int
    rejected: int
    database_changes: int


def ingest_trips(
    max_records: int,
    page_size: int = 5000,
    start_index: int = 0,
    client: TripsClient | None = None,
    store: SQLiteStore | None = None,
) -> IngestionResult:
    """Télécharge une tranche explicite, la contrôle puis l'insère par lots."""

    source = client or TripsClient()
    target = store or SQLiteStore(settings.database_path)
    target.initialize()
    extracted_at = utc_now_iso()
    received = valid_count = rejected = changes = 0
    for offset, payload in source.iter_pages(max_records, page_size, start_index):
        normalized = normalize_features(payload["features"])
        clean = valid_trips(normalized)
        received += len(normalized)
        valid_count += len(clean)
        rejected += len(normalized) - len(clean)
        changes += target.upsert_trips(clean, extracted_at)
        LOGGER.info(
            "Page startIndex=%s: %s valides, %s rejetés",
            offset,
            len(clean),
            len(normalized) - len(clean),
        )
    return IngestionResult(max_records, received, valid_count, rejected, changes)


def collect_current_status(
    client: GBFSClient | None = None, store: SQLiteStore | None = None
) -> tuple[pd.DataFrame, int]:
    """Collecte réellement l'instantané GBFS et le stocke."""

    frame = (client or GBFSClient()).fetch_current()
    target = store or SQLiteStore(settings.database_path)
    target.initialize()
    changes = target.insert_station_status(frame)
    return frame, changes

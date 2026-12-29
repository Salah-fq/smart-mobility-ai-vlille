"""Stockage SQLite explicite et idempotent pour les petits volumes du prototype."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS trips (
    trip_id TEXT PRIMARY KEY,
    started_at_utc TEXT NOT NULL,
    ended_at_utc TEXT,
    start_station_id TEXT NOT NULL,
    start_station_name TEXT,
    end_station_id TEXT,
    end_station_name TEXT,
    duration_minutes REAL,
    source TEXT NOT NULL,
    extracted_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_trips_started ON trips(started_at_utc);
CREATE INDEX IF NOT EXISTS idx_trips_start_station ON trips(start_station_id);

CREATE TABLE IF NOT EXISTS station_status (
    station_id TEXT NOT NULL,
    collected_at_utc TEXT NOT NULL,
    last_reported TEXT,
    num_bikes_available INTEGER,
    num_docks_available INTEGER,
    capacity INTEGER,
    is_installed INTEGER,
    is_renting INTEGER,
    is_returning INTEGER,
    PRIMARY KEY (station_id, collected_at_utc)
);
CREATE INDEX IF NOT EXISTS idx_status_collected ON station_status(collected_at_utc);
"""


class SQLiteStore:
    """Couche de stockage minimale, testable sans ORM."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)

    def upsert_trips(self, frame: pd.DataFrame, extracted_at_utc: str) -> int:
        """Insère les nouveaux trajets ; une relance ne crée pas de doublon."""

        if frame.empty:
            return 0
        columns = [
            "trip_id",
            "started_at_utc",
            "ended_at_utc",
            "start_station_id",
            "nom_station_depart",
            "end_station_id",
            "nom_station_arrivee",
            "duration_minutes",
            "source",
        ]
        data = frame.reindex(columns=columns).copy()
        for column in ("started_at_utc", "ended_at_utc"):
            data[column] = data[column].map(
                lambda value: None if pd.isna(value) else value.isoformat()
            )
        data["extracted_at_utc"] = extracted_at_utc
        records = list(data.itertuples(index=False, name=None))
        statement = """
            INSERT INTO trips (
                trip_id, started_at_utc, ended_at_utc, start_station_id,
                start_station_name, end_station_id, end_station_name,
                duration_minutes, source, extracted_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(trip_id) DO UPDATE SET
                ended_at_utc=excluded.ended_at_utc,
                end_station_id=excluded.end_station_id,
                end_station_name=excluded.end_station_name,
                duration_minutes=excluded.duration_minutes,
                extracted_at_utc=excluded.extracted_at_utc
        """
        with self.connect() as connection:
            before = connection.total_changes
            connection.executemany(statement, records)
            return connection.total_changes - before

    def insert_station_status(self, frame: pd.DataFrame) -> int:
        if frame.empty:
            return 0
        rows = []
        for row in frame.itertuples(index=False):
            rows.append(
                (
                    str(row.station_id),
                    pd.Timestamp(row.collected_at_utc).isoformat(),
                    pd.Timestamp(row.last_reported).isoformat()
                    if pd.notna(row.last_reported)
                    else None,
                    _nullable_int(row.num_bikes_available),
                    _nullable_int(row.num_docks_available),
                    _nullable_int(getattr(row, "capacity", None)),
                    _nullable_bool(row.is_installed),
                    _nullable_bool(row.is_renting),
                    _nullable_bool(row.is_returning),
                )
            )
        statement = """
            INSERT OR REPLACE INTO station_status VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        with self.connect() as connection:
            before = connection.total_changes
            connection.executemany(statement, rows)
            return connection.total_changes - before

    def read_trips(self) -> pd.DataFrame:
        self.initialize()
        with self.connect() as connection:
            frame = pd.read_sql_query("SELECT * FROM trips ORDER BY started_at_utc", connection)
        for column in ("started_at_utc", "ended_at_utc", "extracted_at_utc"):
            frame[column] = pd.to_datetime(frame[column], utc=True, errors="coerce")
        return frame

    def latest_status(self) -> pd.DataFrame:
        self.initialize()
        query = """
            SELECT s.* FROM station_status s
            JOIN (
                SELECT station_id, MAX(collected_at_utc) AS collected_at_utc
                FROM station_status GROUP BY station_id
            ) latest USING (station_id, collected_at_utc)
        """
        with self.connect() as connection:
            frame = pd.read_sql_query(query, connection)
        for column in ("collected_at_utc", "last_reported"):
            frame[column] = pd.to_datetime(frame[column], utc=True, errors="coerce")
        return frame


def _nullable_int(value: object) -> int | None:
    return None if value is None or pd.isna(value) else int(value)


def _nullable_bool(value: object) -> int | None:
    return None if value is None or pd.isna(value) else int(bool(value))

"""Jours fériés et vacances scolaires de Lille (zone B), depuis les calendriers officiels."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from smart_mobility.config import settings
from smart_mobility.utils import build_http_session

HOLIDAYS_URL = "https://calendrier.api.gouv.fr/jours-feries/metropole/{year}.json"
SCHOOL_URL = (
    "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/"
    "fr-en-calendrier-scolaire/records"
)


def fetch_public_holidays(years: list[int]) -> pd.DataFrame:
    session = build_http_session()
    days: dict[str, str] = {}
    for year in years:
        response = session.get(HOLIDAYS_URL.format(year=year), timeout=settings.http_timeout)
        response.raise_for_status()
        days.update(response.json())
    return pd.DataFrame(sorted(days.items()), columns=["date", "name"])


def fetch_school_breaks(since: str) -> pd.DataFrame:
    """Vacances des élèves ; ``end`` est le jour de la reprise, donc exclu."""

    params = {
        "where": f'location="Lille" and end_date>="{since}"',
        "order_by": "start_date",
        "limit": 100,
    }
    response = build_http_session().get(SCHOOL_URL, params=params, timeout=settings.http_timeout)
    response.raise_for_status()
    return parse_school_breaks(response.json()["results"])


def parse_school_breaks(records: list[dict]) -> pd.DataFrame:
    rows = []
    for record in records:
        if record["population"] == "Enseignants":
            continue
        start, end = (
            pd.Timestamp(record[field]).tz_convert(settings.timezone).date()
            for field in ("start_date", "end_date")
        )
        if end > start:
            rows.append(
                {"start": start.isoformat(), "end": end.isoformat(), "name": record["description"]}
            )
    return pd.DataFrame(rows, columns=["start", "end", "name"])


def daily_calendar(days: pd.DatetimeIndex, directory: Path) -> pd.DataFrame:
    """Indicateurs 0/1 pour chaque jour local ; tous sont connus longtemps à l'avance."""

    holidays = pd.to_datetime(pd.read_csv(directory / "public_holidays.csv")["date"])
    breaks = pd.read_csv(directory / "school_breaks.csv", parse_dates=["start", "end"])
    is_break = pd.Series(False, index=days)
    for row in breaks.itertuples():
        is_break |= (days >= row.start) & (days < row.end)
    one_day = pd.Timedelta(days=1)
    return pd.DataFrame(
        {
            "is_holiday": days.isin(holidays),
            "is_school_break": is_break.to_numpy(),
            "holiday_yesterday": (days - one_day).isin(holidays),
            "holiday_tomorrow": (days + one_day).isin(holidays),
            "holiday_last_week": (days - 7 * one_day).isin(holidays),
        },
        index=days,
    ).astype("float32")

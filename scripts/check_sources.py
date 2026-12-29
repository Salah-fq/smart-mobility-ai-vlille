"""Audit léger et non destructif des trois familles de sources officielles."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from smart_mobility.sources.gbfs import GBFSClient
from smart_mobility.sources.trips import TripsClient, normalize_features
from smart_mobility.sources.weather import WeatherClient


def main() -> None:
    checked_at = datetime.now(UTC)
    report: dict[str, object] = {"checked_at_utc": checked_at.isoformat(), "sources": {}}
    sources = report["sources"]
    assert isinstance(sources, dict)

    try:
        gbfs = GBFSClient()
        feeds = gbfs.discover()
        info = gbfs.fetch_station_information()
        status = gbfs.fetch_station_status()
        sources["gbfs"] = {
            "ok": True,
            "feeds": feeds,
            "information_rows": len(info),
            "status_rows": len(status),
            "information_fields": info.columns.tolist(),
            "status_fields": status.columns.tolist(),
            "latest_reported_utc": status["last_reported"].max().isoformat(),
        }
    except Exception as exc:  # rapport de diagnostic CLI
        sources["gbfs"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    try:
        payload = TripsClient().fetch_page(limit=3)
        sample = normalize_features(payload["features"])
        sources["trips"] = {
            "ok": True,
            "number_matched": payload.get("numberMatched"),
            "number_returned": payload.get("numberReturned"),
            "fields": payload["features"][0].get("properties", {}).keys(),
            "sample_first_start_utc": sample["started_at_utc"].min().isoformat(),
            "pagination": next(
                (
                    link.get("href")
                    for link in payload.get("links", [])
                    if link.get("rel") == "next"
                ),
                None,
            ),
        }
    except Exception as exc:
        sources["trips"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    try:
        day = (checked_at - timedelta(days=7)).date()
        weather, _ = WeatherClient().fetch_history(day, day)
        sources["weather"] = {
            "ok": True,
            "rows": len(weather),
            "fields": weather.columns.tolist(),
            "timezone": str(weather["target_hour_local"].dt.tz),
        }
    except Exception as exc:
        sources["weather"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    print(json.dumps(report, indent=2, ensure_ascii=False, default=list))


if __name__ == "__main__":
    main()

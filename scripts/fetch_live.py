"""Télécharge les relevés publiés dans la branche ``live-data``."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from smart_mobility.config import settings
from smart_mobility.utils import build_http_session

URL = (
    "https://raw.githubusercontent.com/Salah-fq/smart-mobility-ai-vlille/live-data/status/{day}.csv"
)
FIRST_DAY = date(2026, 12, 31)


def main() -> None:
    directory = settings.raw_dir / "live"
    directory.mkdir(parents=True, exist_ok=True)
    session = build_http_session()
    today = datetime.now(UTC).date()
    day = FIRST_DAY
    while day <= today:
        path = directory / f"{day}.csv"
        # Un jour terminé depuis plus d'un jour ne change plus.
        if not path.exists() or day >= today - timedelta(days=1):
            response = session.get(URL.format(day=day), timeout=settings.http_timeout)
            if response.status_code == 404:
                print(f"{day} : aucun relevé")
            else:
                response.raise_for_status()
                path.write_bytes(response.content)
                print(f"{day} : {len(response.text.splitlines())} relevés")
        day += timedelta(days=1)


if __name__ == "__main__":
    main()

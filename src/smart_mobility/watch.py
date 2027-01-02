"""Surveillance de la collecte : les relevés arrivent-ils encore, et changent-ils ?

Ce module n'utilise que la bibliothèque standard, comme la collecte.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

MAX_AGE = timedelta(minutes=40)
FROZEN_AFTER = timedelta(hours=3)


def _split(line: str) -> tuple[datetime, str]:
    instant, cells = line.split(",", 1)
    return datetime.strptime(instant, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC), cells


def find_problem(lines: list[str], now: datetime) -> str | None:
    """Décrit la panne en une phrase, ou renvoie ``None`` si tout va bien.

    ``lines`` contient les relevés récents, du plus ancien au plus récent.
    """

    if not lines:
        return "Aucun relevé trouvé."
    last, cells = _split(lines[-1])
    age = now - last
    if age > MAX_AGE:
        minutes = int(age.total_seconds() // 60)
        return f"Dernier relevé le {last:%d/%m/%Y à %H:%M} UTC, il y a {minutes} minutes."
    # Des relevés qui arrivent mais ne changent plus : la source est figée.
    since = last
    for line in reversed(lines[:-1]):
        instant, previous = _split(line)
        if previous != cells:
            break
        since = instant
    if last - since >= FROZEN_AFTER:
        return f"Les relevés arrivent, mais sont identiques depuis le {since:%d/%m/%Y à %H:%M} UTC."
    return None

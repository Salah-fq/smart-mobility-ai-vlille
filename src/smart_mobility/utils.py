"""Utilitaires HTTP, dates et empreintes reproductibles."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from smart_mobility.config import settings


def build_http_session() -> requests.Session:
    """Construit une session avec reprises limitées et User-Agent explicite."""

    retry = Retry(
        total=4,
        connect=4,
        read=4,
        backoff_factor=0.6,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "HEAD"}),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    session.headers.update({"User-Agent": settings.user_agent, "Accept": "application/json"})
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    return session


def utc_now_iso() -> str:
    """Retourne l'instant courant UTC avec fuseau explicite."""

    return datetime.now(UTC).isoformat()


def stable_hash(payload: Mapping[str, Any]) -> str:
    """Produit un identifiant déterministe sans dépendre de l'ordre des clés."""

    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()
    return hashlib.sha256(encoded).hexdigest()

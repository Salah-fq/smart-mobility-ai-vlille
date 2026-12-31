"""Configuration centralisée du projet."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    """Paramètres avec valeurs sûres et surcharge possible par environnement."""

    project_root: Path = PROJECT_ROOT
    timezone: str = "Europe/Paris"
    lille_latitude: float = 50.6292
    lille_longitude: float = 3.0573
    gbfs_discovery_url: str = "https://media.ilevia.fr/opendata/gbfs.json"
    trips_items_url: str = (
        "https://data.lillemetropole.fr/geoserver/ogc/features/v1/collections/"
        "dsp_ilevia:emprunt/items"
    )
    open_meteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    http_timeout: int = int(os.getenv("SMART_MOBILITY_HTTP_TIMEOUT", "30"))
    user_agent: str = os.getenv(
        "SMART_MOBILITY_USER_AGENT",
        "smart-mobility-ai-vlille/0.1 (academic project)",
    )
    pilot_count: int = int(os.getenv("SMART_MOBILITY_PILOT_COUNT", "10"))

    @property
    def data_dir(self) -> Path:
        return self.project_root / "data"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def history_dir(self) -> Path:
        return self.raw_dir / "trips"

    @property
    def reference_dir(self) -> Path:
        return self.data_dir / "reference"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def models_dir(self) -> Path:
        return self.project_root / "models"

    @property
    def reports_dir(self) -> Path:
        return self.project_root / "reports"

    @property
    def database_path(self) -> Path:
        configured = os.getenv("SMART_MOBILITY_DB")
        return Path(configured) if configured else self.data_dir / "smart_mobility.sqlite"

    def ensure_directories(self) -> None:
        """Crée uniquement les répertoires locaux attendus."""

        for path in (
            self.raw_dir,
            self.processed_dir,
            self.models_dir,
            self.reports_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()

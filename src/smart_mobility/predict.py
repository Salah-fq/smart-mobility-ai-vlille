"""Chargement prudent d'un artefact local et prédiction de demande."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd


def load_local_artifact(path: Path, trusted_models_dir: Path) -> dict[str, Any]:
    """Refuse tout pickle hors du répertoire local explicitement approuvé."""

    resolved = path.resolve()
    trusted = trusted_models_dir.resolve()
    if trusted not in resolved.parents or resolved.suffix != ".joblib":
        raise ValueError("Artefact refusé: seuls les .joblib locaux de models/ sont autorisés")
    artifact = joblib.load(resolved)
    if (
        not isinstance(artifact, dict)
        or "pipeline" not in artifact
        or "feature_columns" not in artifact
    ):
        raise ValueError("Artefact de modèle invalide")
    return artifact


def predict_departures(artifact: dict[str, Any], rows: pd.DataFrame) -> np.ndarray:
    missing = set(artifact["feature_columns"]) - set(rows.columns)
    if missing:
        raise ValueError(f"Variables manquantes pour la prédiction: {sorted(missing)}")
    values = artifact["pipeline"].predict(rows[artifact["feature_columns"]])
    return np.clip(values, 0, None)

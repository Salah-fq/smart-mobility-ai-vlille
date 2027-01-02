"""Tableau de score : chaque méthode est notée, jour après jour, sur ce qui est arrivé.

Une méthode qui apprend n'utilise, pour noter un jour, que des résultats connus avant ce jour.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from smart_mobility.availability import (
    HORIZON,
    SLOT,
    TARGETS,
    RateByLevel,
    coverage,
    no_change,
)

# Début de la collecte en continu ; avant, GitHub ne lançait qu'un relevé toutes les 4 à 11 h.
CONTINUOUS_SINCE = pd.Timestamp("2027-01-02T10:00Z")
NEEDED_DAYS = 21
SLOTS_PER_DAY = int(pd.Timedelta(days=1) / SLOT)
MIN_DAYS_FOR_INTERVAL = 7
# « all » : toutes les stations ; « useful » : celles qui ne sont pas encore vides (ou pleines).
SCOPES = ("all", "useful")


def score_days(examples: pd.DataFrame) -> list[dict]:
    """Erreurs de chaque méthode par jour UTC.

    ``past_rate`` vaut ``None`` tant que moins d'un jour complet de résultats la précède.
    """

    rows = []
    for day, today in examples.groupby(examples["slot"].dt.floor("D")):
        past = examples[examples["slot"] + HORIZON < day]
        ready = past["slot"].nunique() >= SLOTS_PER_DAY
        row = {"day": f"{day:%Y-%m-%d}", "slots": int(today["slot"].nunique())}
        for target in TARGETS:
            outcome = today[f"will_be_{target}"].to_numpy(dtype=float)
            errors = {"no_change": (no_change(today, target) - outcome) ** 2, "past_rate": None}
            if ready:
                learned = RateByLevel(target).fit(past)
                errors["past_rate"] = (learned.predict(today) - outcome) ** 2
            masks = {"all": np.ones(len(today), bool), "useful": ~today[f"is_{target}"].to_numpy()}
            row[target] = {
                scope: {
                    "n": int(mask.sum()),
                    "events": int(outcome[mask].sum()),
                    **{
                        name: None if error is None else float(error[mask].sum())
                        for name, error in errors.items()
                    },
                }
                for scope, mask in masks.items()
            }
        rows.append(row)
    return rows


def reduction(rows: list[dict], target: str, scope: str) -> dict | None:
    """Erreur en moins de « fréquence passée » face à « rien ne change », en part de l'erreur.

    L'intervalle à 95 % rééchantillonne des jours entiers ; il n'est pas donné sous sept jours.
    """

    cells = [row[target][scope] for row in rows]
    reference = np.array([cell["no_change"] for cell in cells])
    method = np.array([cell["past_rate"] for cell in cells])
    if not reference.sum():
        return None
    result = {"value": 1 - method.sum() / reference.sum(), "low": None, "high": None}
    if len(rows) >= MIN_DAYS_FOR_INTERVAL:
        picks = np.random.default_rng(42).integers(0, len(rows), size=(2000, len(rows)))
        totals = reference[picks].sum(axis=1)
        values = 1 - method[picks].sum(axis=1)[totals > 0] / totals[totals > 0]
        result["low"], result["high"] = (float(v) for v in np.quantile(values, [0.025, 0.975]))
    return result


def summarize(rows: list[dict]) -> dict | None:
    """Score moyen de chaque méthode, toujours sur les mêmes prévisions."""

    if not rows:
        return None
    # Dès que la seconde méthode existe, seuls les jours qu'elle a notés comptent pour les deux.
    common = [row for row in rows if row["empty"]["all"]["past_rate"] is not None]
    used = common or rows
    summary: dict = {"from": used[0]["day"], "to": used[-1]["day"], "days": len(used)}
    for target in TARGETS:
        summary[target] = {}
        for scope in SCOPES:
            cells = [row[target][scope] for row in used]
            count = sum(cell["n"] for cell in cells)

            def mean(name: str, cells=cells, count=count) -> float | None:
                return sum(cell[name] for cell in cells) / count if count else None

            summary[target][scope] = {
                "n": count,
                "events": sum(cell["events"] for cell in cells),
                "no_change": mean("no_change"),
                "past_rate": mean("past_rate") if common else None,
                "reduction": reduction(used, target, scope) if common else None,
            }
    return summary


def build_scoreboard(
    snapshots: pd.DataFrame, examples: pd.DataFrame, now: pd.Timestamp, since: pd.Timestamp
) -> dict:
    """Contenu complet du fichier lu par la page."""

    rows = score_days(examples)
    return {
        "generated_at_utc": now.isoformat(),
        "last_snapshot_utc": snapshots["collected_at_utc"].max().isoformat(),
        "needed_days": NEEDED_DAYS,
        **coverage(snapshots, examples, since),
        "summary": summarize(rows),
        "days": rows,
    }

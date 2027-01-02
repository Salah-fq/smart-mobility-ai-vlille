"""Ouvre un ticket GitHub si la collecte s'arrête, le ferme quand elle reprend."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from smart_mobility.watch import find_problem  # noqa: E402

TITLE = "La collecte des vélos est arrêtée"
HELP = """{problem}

La carte et le futur modèle n'ont plus de relevés à jour.

1. Lire le dernier lancement : {runs}
2. S'il n'y en a aucun en cours, le relancer avec *Run workflow*.

Ce ticket se fermera seul quand les relevés reprendront."""


def run(*command: str) -> str:
    """Lance une commande, avec quelques reprises en cas de coupure."""

    for attempt in range(3):
        try:
            return subprocess.run(
                command, capture_output=True, text=True, encoding="utf-8", timeout=60, check=True
            ).stdout
        except subprocess.SubprocessError as error:
            reason = (getattr(error, "stderr", None) or str(error)).strip()
        time.sleep(5 * (attempt + 1))
    raise SystemExit(f"Échec de {' '.join(command[:3])} : {reason}")


def read_recent() -> list[str]:
    """Lit les deux derniers jours de relevés dans la branche ``live-data``."""

    run("git", "fetch", "--quiet", "--depth", "1", "origin", "live-data")
    names = run("git", "ls-tree", "--name-only", "FETCH_HEAD", "status/").split()
    days = sorted(name for name in names if name.endswith(".csv"))[-2:]
    return [line for day in days for line in run("git", "show", f"FETCH_HEAD:{day}").splitlines()]


def open_tickets() -> list[str]:
    """Numéros des tickets ouverts par ce script, d'habitude un seul."""

    found = run(
        "gh", "issue", "list", "--state", "open", "--app", "github-actions",
        "--limit", "100", "--json", "number,title",
    )  # fmt: skip
    return [str(item["number"]) for item in json.loads(found) if item["title"] == TITLE]


def report(problem: str | None) -> None:
    """Un seul ticket par panne : pas de nouveau message tant qu'elle dure."""

    tickets = open_tickets()
    if problem and not tickets:
        repository = os.environ["GITHUB_REPOSITORY"]
        body = HELP.format(
            problem=problem,
            runs=f"https://github.com/{repository}/actions/workflows/collect.yml",
        )
        owner = os.environ["GITHUB_REPOSITORY_OWNER"]
        run("gh", "issue", "create", "--title", TITLE, "--body", body, "--assignee", owner)
        print("Ticket ouvert.")
    elif not problem:
        for ticket in tickets:
            run("gh", "issue", "close", ticket, "--comment", "Les relevés ont repris.")
            print(f"Ticket {ticket} fermé.")


def check(dry_run: bool) -> str | None:
    problem = find_problem(read_recent(), datetime.now(UTC))
    print(problem or "Collecte en marche.", flush=True)
    if not dry_run:
        report(problem)
    return problem


def main() -> None:
    parser = argparse.ArgumentParser(description="Surveiller la collecte.")
    parser.add_argument("--recheck", type=float, default=0, help="Second contrôle, en minutes")
    parser.add_argument("--dry-run", action="store_true", help="Afficher sans toucher aux tickets")
    args = parser.parse_args()
    if not check(args.dry_run) and args.recheck:
        time.sleep(args.recheck * 60)
        check(args.dry_run)


if __name__ == "__main__":
    main()

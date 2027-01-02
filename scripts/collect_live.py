"""Relève les vélos disponibles : une fois, ou en continu. Lancé par GitHub Actions."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from smart_mobility.live import (  # noqa: E402
    append_snapshot,
    fetch_status,
    format_snapshot,
    snapshot_times,
)

# Cinq relevés manqués : plus de 40 minutes sans donnée, le seuil de smart_mobility.watch.
MISSED_BEFORE_ALERT = 5


def take_snapshot(output: Path) -> str:
    line = format_snapshot(fetch_status(), datetime.now(UTC))
    path = append_snapshot(output, line)
    opened = line.count(":1 ") + line.endswith(":1")
    print(f"{line[:20]} : {opened} stations ouvertes -> {path}", flush=True)
    return line[:20]


def save(output: Path, instant: str) -> bool:
    """Enregistre et envoie le relevé. Un envoi raté repart avec le relevé suivant."""

    git = ["git", "-C", str(output)]
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "--quiet", "-m", f"Snapshot {instant}"], check=True)
    for attempt in range(3):
        if subprocess.run([*git, "push", "--quiet", "origin", "HEAD"], timeout=60).returncode == 0:
            return True
        time.sleep(5 * (attempt + 1))
    return False


def call_watch(workflow: str) -> None:
    """Demande un contrôle immédiat. Son échec ne doit pas gêner la collecte."""

    try:
        subprocess.run(["gh", "workflow", "run", workflow, "--ref", "main"], timeout=60)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Contrôle non demandé : {type(error).__name__}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Relever les vélos disponibles.")
    parser.add_argument("--output", type=Path, required=True, help="Dossier des relevés")
    parser.add_argument("--minutes", type=float, default=0, help="Durée ; 0 : un seul relevé")
    parser.add_argument("--every", type=float, default=10, help="Minutes entre deux relevés")
    parser.add_argument("--push", action="store_true", help="Envoyer chaque relevé avec Git")
    parser.add_argument("--watch", help="Workflow à lancer quand les relevés s'arrêtent")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    now = time.time()
    times = snapshot_times(now, args.minutes, args.every) if args.minutes else [now]
    taken, saved, missed = 0, not args.push, 0
    for moment in times:
        time.sleep(max(0, moment - time.time()))
        done = False
        # Une panne ne doit pas arrêter les relevés suivants.
        try:
            instant = take_snapshot(args.output)
            taken += 1
            if args.push:
                saved = False
                saved = save(args.output, instant)
            done = saved
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            print(f"Relevé manqué : {type(error).__name__}: {error}", flush=True)
        # Un contrôle au début de la panne, un autre quand les relevés reprennent.
        resumed = done and missed >= MISSED_BEFORE_ALERT
        missed = 0 if done else missed + 1
        if args.watch and (resumed or missed == MISSED_BEFORE_ALERT):
            call_watch(args.watch)
    print(f"{taken} relevés sur {len(times)}")
    if not taken or not saved:
        raise SystemExit("Aucun relevé, ou dernier envoi raté.")


if __name__ == "__main__":
    main()

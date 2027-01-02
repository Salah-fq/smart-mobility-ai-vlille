import importlib.util
import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from smart_mobility.watch import find_problem

NOW = datetime(2027, 1, 3, 0, 5, tzinfo=UTC)


def load(name):
    path = Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshots(last, count, frozen=False):
    """Un relevé toutes les dix minutes, du plus ancien au plus récent."""

    return [
        f"{last - timedelta(minutes=10 * k):%Y-%m-%dT%H:%M:%SZ},1:{0 if frozen else k % 2}:5:1"
        for k in reversed(range(count))
    ]


@pytest.mark.parametrize("minutes, late", [(5, False), (40, False), (41, True), (600, True)])
def test_late_collection_is_reported(minutes, late):
    problem = find_problem(snapshots(NOW - timedelta(minutes=minutes), 30), NOW)
    assert (problem is not None) == late
    assert not late or f"il y a {minutes} minutes" in problem


def test_missing_and_frozen_data_are_reported():
    assert find_problem([], NOW) == "Aucun relevé trouvé."
    assert find_problem(snapshots(NOW, 18, frozen=True), NOW) is None
    assert "identiques depuis le 02/01/2027 à 21:05" in find_problem(
        snapshots(NOW, 19, frozen=True), NOW
    )


def test_one_ticket_per_outage(monkeypatch):
    watch = load("watch_collection")
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/project")
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER", "someone")
    # Un ticket sans rapport ne doit jamais être touché.
    tickets, calls = {7: "Autre sujet"}, []

    def fake_run(*command):
        calls.append(command[2])
        if command[2] == "list":
            return json.dumps([{"number": n, "title": t} for n, t in tickets.items()])
        if command[2] == "create":
            assert "actions/workflows/collect.yml" in command[command.index("--body") + 1]
            tickets[max(tickets) + 1] = command[command.index("--title") + 1]
        if command[2] == "close":
            del tickets[int(command[3])]
        return ""

    monkeypatch.setattr(watch, "run", fake_run)
    for problem in (None, "panne", "panne", None, None, "panne"):
        watch.report(problem)
    assert [call for call in calls if call != "list"] == ["create", "close", "create"]
    assert tickets == {7: "Autre sujet", 8: watch.TITLE}


def test_recent_snapshots_are_read_from_the_remote_branch(tmp_path, monkeypatch):
    watch = load("watch_collection")

    def git(where, *command):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
        subprocess.run(
            ["git", "-C", str(where), *identity, *command], check=True, capture_output=True
        )

    source, clone = tmp_path / "source", tmp_path / "clone"
    (source / "status").mkdir(parents=True)
    git(source, "init", "--initial-branch", "live-data")
    for day in ("2027-01-01", "2027-01-02", "2027-01-03"):
        (source / "status" / f"{day}.csv").write_text(f"{day}T00:00:00Z,1:2:3:1\n")
    git(source, "add", ".")
    git(source, "commit", "-m", "snapshots")
    clone.mkdir()
    git(clone, "init")
    git(clone, "remote", "add", "origin", str(source))
    monkeypatch.chdir(clone)
    assert [line[:10] for line in watch.read_recent()] == ["2027-01-02", "2027-01-03"]


@pytest.mark.parametrize(
    "results, expected",
    [
        ("....x..", []),
        ("..xxxx..", []),
        ("..xxxxxxx...", [6, 9]),
        ("xxxxx.xxxxx", [4, 5, 10]),
    ],
)
def test_collector_asks_for_a_check_when_data_stop_and_resume(
    tmp_path, monkeypatch, results, expected
):
    collect = load("collect_live")
    position, asked = iter(range(len(results))), []
    current = [0]

    def snapshot(_):
        current[0] = next(position)
        if results[current[0]] == "x":
            raise OSError("source coupée")
        return "2027-01-02T00:00:00Z"

    monkeypatch.setattr(collect, "take_snapshot", snapshot)
    monkeypatch.setattr(collect, "save", lambda *_: True)
    monkeypatch.setattr(collect, "snapshot_times", lambda *_: [0] * len(results))
    monkeypatch.setattr(collect, "call_watch", lambda _: asked.append(current[0]))
    monkeypatch.setattr(
        "sys.argv",
        ["collect", "--output", str(tmp_path), "--minutes", "1", "--push", "--watch", "watch.yml"],
    )
    collect.main()
    assert asked == expected

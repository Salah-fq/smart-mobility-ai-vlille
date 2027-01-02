from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pandas as pd

from smart_mobility.availability import read_snapshots

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_live_page.py"


def test_page_data_uses_the_last_snapshot_and_keeps_gaps(tmp_path):
    spec = importlib.util.spec_from_file_location("build_live_page", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    (tmp_path / "2027-01-04.csv").write_text(
        "2027-01-04T10:00:00Z,1:3:7:1 2:5:5:1\n"
        "2027-01-04T11:00:00Z,1:0:10:1 2:5:5:0\n"
        "2027-01-04T11:20:00Z,1:2:8:1 2:5:5:0\n"
    )
    stations = pd.DataFrame(
        {"station_id": ["1", "2"], "name": ["Un", "Deux"], "lat": 50.6, "lon": 3.0}
    )
    data = script.page_data(read_snapshots(tmp_path), stations)
    json.dumps(data, allow_nan=False)
    one, two = data["stations"]
    assert (one["bikes"], one["docks"], one["open"]) == (2, 8, True)
    assert not two["open"]
    assert len(one["history"]) == 145
    assert one["history"][-3:] == [0, None, 2]
    assert two["history"][-1] is None
    assert data["reference_no_change"]["examples"] == 1
    assert data["reference_no_change"]["empty"] == {"events": 1, "brier": 1.0}

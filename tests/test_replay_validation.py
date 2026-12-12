"""
test_replay_validation.py — runs the existing replay checks on every committed demo replay
(replay/demo/*/ with a manifest.json). Read-only; no SUMO needed.

* test_replay_folder_is_valid: the standalone validator `python replay/validate_replay.py <folder>`
  (JSON Schemas, CSV headers, manifest sha256, 1 s time continuity, state length = number of TLS
  links, every vehicle lane exists in replay/network/network.json) must exit 0 (VALID).
* test_stored_comparison_has_no_mismatch: contract rule A2 (replay/CONTRACT.md, metrics.json): no
  field of the metrics.json `stored_comparison` block has status "mismatch".
* test_metrics_gridlock_follows_definition_a: metrics.json `gridlock` equals
  int(n_arrived_cars < 0.9 × n_scheduled_cars) (Definition A, replay/CONTRACT.md).
* test_every_transition_is_yellow_3s_then_allred_3s: in signals.csv.gz every phase change runs
  yellow 3 s then all-red 3 s.
* test_realplan_green_durations_within_plan_limits: in the real-plan replays every green respects
  the plan's min/max green (PT: min 8 s, cap 30 s).

These check recorded episodes only; they do not run SUMO.
"""
from __future__ import annotations

import csv
import gzip
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "replay" / "demo"
VALIDATOR = REPO / "replay" / "validate_replay.py"
FOLDERS = sorted(p.name for p in DEMO.iterdir() if (p / "manifest.json").is_file())


def _metrics(folder: str) -> dict:
    return json.loads((DEMO / folder / "metrics.json").read_text(encoding="utf-8"))


@pytest.mark.req("FR-19")
def test_demo_folders_exist():
    assert FOLDERS, f"no replay folder with a manifest.json under {DEMO}"


@pytest.mark.req("FR-01", "FR-19", "NFR-05")
@pytest.mark.parametrize("folder", FOLDERS)
def test_replay_folder_is_valid(folder):
    r = subprocess.run([sys.executable, str(VALIDATOR), str(DEMO / folder)], cwd=REPO,
                       capture_output=True, text=True, encoding="utf-8", timeout=300,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "RESULT: VALID" in r.stdout


@pytest.mark.req("FR-20")
@pytest.mark.parametrize("folder", FOLDERS)
def test_stored_comparison_has_no_mismatch(folder):
    sc = _metrics(folder)["stored_comparison"]
    assert sc, "empty stored_comparison block"
    bad = {k: v for k, v in sc.items() if v["status"] == "mismatch"}
    assert not bad, bad


@pytest.mark.req("FR-15")
@pytest.mark.parametrize("folder", FOLDERS)
def test_metrics_gridlock_follows_definition_a(folder):
    m = _metrics(folder)
    assert m["gridlock"] == int(m["n_arrived_cars"] < 0.9 * m["n_scheduled_cars"])


def _phase_runs(folder: str):
    """Consecutive runs of the signals.csv.gz `phase` column: [(phase, seconds), ...] (1 row = 1 s)."""
    with gzip.open(DEMO / folder / "signals.csv.gz", "rt", encoding="utf-8", newline="") as f:
        return [(k, len(list(g))) for k, g in itertools.groupby(r["phase"] for r in csv.DictReader(f))]


@pytest.mark.req("FR-04")
@pytest.mark.parametrize("folder", FOLDERS)
def test_every_transition_is_yellow_3s_then_allred_3s(folder):
    """Every yellow run lasts 3 s and is followed by an all-red run of 3 s, which is followed by a
    green (replay/CONTRACT.md "Built-in validation" 2; PREREGISTRATION §2). A run cut by the end of
    the recording may be shorter."""
    runs = _phase_runs(folder)
    bad = []
    for i, (k, n) in enumerate(runs):
        last = i == len(runs) - 1
        if k == "yellow" and not last and (n != 3 or runs[i + 1][0] != "allred"):
            bad.append((i, k, n))
        if k == "allred" and (runs[i - 1][0] != "yellow" or
                              (not last and (n != 3 or runs[i + 1][0] in ("yellow", "allred")))):
            bad.append((i, k, n))
    assert not bad, bad[:5]


REALPLAN = [f for f in FOLDERS if f.startswith("realplan_")]
LIMITS = json.loads((REPO / "sumo" / "v2s" / "real_plan_limits.json").read_text(encoding="utf-8"))["phases"]
# P1-P4 from the municipal plan; PT min 8 s and cap 30 s are the study's assumptions
# (PREREGISTRATION §2; rl/real_plan_study/rp_config.py MIN_GREEN / MAX_GREEN).
MIN_GREEN = {p: LIMITS[p]["min_green_s"] for p in ("P1", "P2", "P3", "P4")} | {"PT": 8}
MAX_GREEN = {p: LIMITS[p]["max_green_s"] for p in ("P1", "P2", "P3", "P4")} | {"PT": 30}


@pytest.mark.req("FR-03", "FR-05")
@pytest.mark.parametrize("folder", REALPLAN)
def test_realplan_green_durations_within_plan_limits(folder):
    """Real-plan replays: every green of P1-P4 and PT lasts at least its min green (except a green
    cut by the start or end of the recording) and at most its max green (PT: the 30 s cap)."""
    runs = _phase_runs(folder)
    bad = [(i, k, n) for i, (k, n) in enumerate(runs) if k in MAX_GREEN and (
        n > MAX_GREEN[k] or (n < MIN_GREEN[k] and 0 < i < len(runs) - 1))]
    assert not bad, bad[:5]

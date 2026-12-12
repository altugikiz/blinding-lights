"""
test_e2e_realplan.py — end-to-end test of the main (real-plan) study: re-records the two committed
real-plan demo replays with replay/record_realplan.py (its existing CLI) into pytest's tmp_path and
compares the result with the committed folders.

Chain exercised: frozen jobs_v3.json unit + seed check -> model sha256 check (RL) -> demand file
generation -> one SUMO 1.27.1 episode on sumo/v2s/ with the main real-plan program, driven by the
study's own episode code (v3_episode.run_spec, as the Kaggle runner) with the frozen replica
(replica:3:20) or the v3 RL model (v3_eps_5107, max-red enforced, forced green actuated) ->
live metrics (car E3, tram delay, arrivals, gridlock) and the study's per-second signal checks ->
replay export, stored comparison with per_episode.csv and the exporter's built-in validation.

The CLI arguments (label, scenario, density, seed, window) are read from each committed folder's
manifest.json. Expected metrics come from the committed metrics.json and are compared with the
tolerance its stored_comparison block records (floats: ± half a unit of the last decimal,
counts: exact). The committed values are also pinned below (EXPECTED).

Byte comparison with the committed folder:
  * events.csv: byte-identical.
  * metrics.json: byte-identical after CRLF -> LF (record_realplan.py now writes it with LF on
    every OS; the CRLF -> LF step is kept from before that fix); also equal as parsed JSON.
  * vehicles.csv.gz, signals.csv.gz: the DECOMPRESSED content is byte-identical. The .gz bytes are
    not compared: gzip stores the write time in its header, so the .gz bytes (and their sha256 in
    manifest.json) differ on every run.
  * manifest.json: equal as parsed JSON except git_commit and provenance.source_commit (the commit
    the recording was made from) and files[].sha256 (follows from the .gz headers above).
Skipped when SUMO is not installed. Runtime about 20 s per episode on the reference Mac.
"""
from __future__ import annotations

import copy
import importlib.util
import csv
import gzip
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "replay" / "demo"
RECORDER = REPO / "replay" / "record_realplan.py"
VALIDATOR = REPO / "replay" / "validate_replay.py"

# Committed demo values (replay/demo/realplan_*/metrics.json): car E3 s, tram delay s, arrived, scheduled.
EXPECTED = {
    "realplan_replica-3-20_main2x_20011_0809": (24.21, 2.57, 944, 966),
    "realplan_v3eps5107_main2x_20011_0809": (50.22, 4.17, 937, 966),
}


def _sumo_bin():
    """rl/sumo_bin.py, the resolver the launch code uses (loaded by path: rl/ is not put on sys.path)."""
    spec = importlib.util.spec_from_file_location("sumo_bin", REPO / "rl" / "sumo_bin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def _sumo_installed():
    """Skip only when the binary rp_config.sumo_cmd starts (same resolver) does not exist.
    SUMO_HOME is also required: the study modules import traci from SUMO's tools."""
    return bool(os.environ.get("SUMO_HOME")) and _sumo_bin().sumo_available("sumo")


CASES = [
    pytest.param("realplan_replica-3-20_main2x_20011_0809", marks=pytest.mark.req("FR-07"), id="replica"),
    pytest.param("realplan_v3eps5107_main2x_20011_0809", marks=pytest.mark.req("FR-09", "FR-10", "FR-11"),
                 id="v3_eps_5107"),
]


def _json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _gunzip(p: Path) -> bytes:
    with gzip.open(p, "rb") as f:
        return f.read()


def _phase_runs(folder: Path):
    text = _gunzip(folder / "signals.csv.gz").decode("utf-8")
    return [(k, len(list(g))) for k, g in itertools.groupby(r["phase"] for r in csv.DictReader(io.StringIO(text)))]


@pytest.mark.skipif(not _sumo_installed(), reason="SUMO is not installed (SUMO_HOME unset or no sumo binary); see SETUP.md §3")
@pytest.mark.req("FR-01", "FR-02", "FR-03", "FR-04", "FR-05", "FR-12", "FR-14", "FR-15", "FR-19", "FR-20",
                 "NFR-01", "NFR-04")
@pytest.mark.parametrize("demo", CASES)
def test_realplan_episode_reproduces_committed_demo(demo, tmp_path):
    ref = DEMO / demo
    man, met = _json(ref / "manifest.json"), _json(ref / "metrics.json")
    exp = EXPECTED[demo]
    assert (met["car_e3_s"], met["tram_delay_s"], met["n_arrived_cars"], met["n_scheduled_cars"]) == exp

    out = tmp_path / demo
    args = ["--label", man["study"]["label"], "--scenario", man["study"]["scenario_key"],
            "--density", man["density"], "--seed", str(man["seed"]), "--window", man["window"]["key"],
            "--out", str(out), "--work", str(tmp_path / "work")]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, str(RECORDER), *args], cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", timeout=1200, env=env)
    assert r.returncode == 0, f"record_realplan.py exited {r.returncode}:\n{r.stdout[-3000:]}{r.stderr[-3000:]}"

    v = subprocess.run([sys.executable, str(VALIDATOR), str(out)], cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", timeout=300, env=env)
    assert v.returncode == 0 and "RESULT: VALID" in v.stdout, v.stdout[-2000:]

    # stored comparison: no mismatch; every field that has a stored value matches
    got = _json(out / "metrics.json")
    sc = got["stored_comparison"]
    assert not [k for k, x in sc.items() if x["status"] == "mismatch"], sc
    assert all(x["status"] == "match" for x in sc.values() if x["stored"] is not None), sc
    assert {k for k, x in sc.items() if x["status"] == "match"} == \
           {k for k, x in met["stored_comparison"].items() if x["status"] == "match"}

    # metrics equal the committed demo, with the committed stored_comparison tolerances
    for k in ("car_e3_s", "tram_delay_s", "n_arrived_cars", "n_scheduled_cars", "gridlock"):
        tol = met["stored_comparison"][k]["tolerance"]
        assert abs(got[k] - met[k]) <= tol, (k, got[k], met[k], tol)
    assert got["gridlock"] == int(got["n_arrived_cars"] < 0.9 * got["n_scheduled_cars"]) == 0

    # byte comparison (see the module docstring for what is excluded and why)
    assert (out / "events.csv").read_bytes() == (ref / "events.csv").read_bytes()
    assert (out / "metrics.json").read_bytes().replace(b"\r\n", b"\n") == (ref / "metrics.json").read_bytes()
    assert got == met
    for name in ("vehicles.csv.gz", "signals.csv.gz"):
        assert _gunzip(out / name) == _gunzip(ref / name), f"{name}: decompressed content differs"

    def comparable(m):
        m = copy.deepcopy(m)
        m.pop("git_commit")
        m["provenance"].pop("source_commit")
        m["files"] = [f["name"] for f in m["files"]]
        return m
    assert comparable(_json(out / "manifest.json")) == comparable(man)

    # real-plan greens within the plan limits (P1-P4 from the plan; PT min 8 s / cap 30 s, §2)
    lim = _json(REPO / "sumo" / "v2s" / "real_plan_limits.json")["phases"]
    lo = {p: lim[p]["min_green_s"] for p in ("P1", "P2", "P3", "P4")} | {"PT": 8}
    hi = {p: lim[p]["max_green_s"] for p in ("P1", "P2", "P3", "P4")} | {"PT": 30}
    runs = _phase_runs(out)
    assert not [(i, k, n) for i, (k, n) in enumerate(runs)
                if k in hi and (n > hi[k] or (n < lo[k] and 0 < i < len(runs) - 1))]

    shutil.rmtree(tmp_path / "work", ignore_errors=True)

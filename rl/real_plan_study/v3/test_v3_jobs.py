"""
test_v3_jobs.py — the frozen v3 job list and the v3 Kaggle runner's guards (PREREGISTRATION
Amendment 5). EXPLORATORY. No simulation.

Run: rl/venv/bin/python -m pytest -q rl/real_plan_study/v3/test_v3_jobs.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_jobs_v3 as MJ                            # noqa: E402
import v3_episode as V                               # noqa: E402

REPO = MJ.REPO
RUNNER = REPO / "rl" / "cloud" / "v3_kaggle.py"


def jobs():
    return json.load(open(V.JOBS_V3, encoding="utf-8"))


@pytest.mark.req("FR-13", "NFR-04", "NFR-05")
def test_frozen_hash_matches_file():
    assert V.PE.file_sha256(V.JOBS_V3) == V.FROZEN_JOBS_V3_SHA256
    V.frozen_jobs()                                  # does not raise


@pytest.mark.req("FR-13", "NFR-04")
def test_make_jobs_reproduces_frozen_file(tmp_path):
    out = tmp_path / "jobs_v3.json"
    subprocess.run([sys.executable, str(HERE / "make_jobs_v3.py"), "--out", str(out)], check=True,
                   capture_output=True)
    assert out.read_bytes() == V.JOBS_V3.read_bytes()


@pytest.mark.req("FR-11")
def test_training_block():
    t = jobs()["train"]
    assert t["seeds"] == list(range(5101, 5117)) and [r["run"] for r in t["runs"]] == [f"eps_{s}" for s in t["seeds"]]
    assert (t["arm"], t["design"], t["forced_green"], t["steps"], t["ckpt_interval"]) == \
        ("eps", "v2", "actuated", 200_000, 10_000)
    assert t["sigma_v2"] == 12.9444
    assert t["collapse_probe"] == {"seed": 1_100_005, "density": "2x", "window": "0809", "scenario": "main"}


@pytest.mark.req("FR-12", "FR-13")
def test_eval_block():
    e = jobs()["eval"]
    assert e["eval_seeds"] == list(range(20001, 20021)) and e["windows"] == ["0809", "1700"]
    assert e["scenarios"] == ["main", "sens"] and e["densities"] == ["1x", "2x", "3x"]
    u = e["units"]
    assert [x["order"] for x in u] == list(range(len(u)))
    assert len({x["unit"] for x in u}) == len(u) == 180
    v3 = [x for x in u if x["mode"] == "v3" and x["block"] == "eval"]
    assert len(v3) == 16 * 6
    base = [x for x in u if x["kind"] == "baseline" and x["block"] == "eval"]
    assert sorted({x["ctrl"] for x in base}) == ["fixed", "mp:headlink", "replica:3:20"] and len(base) == 18
    v2 = [x for x in u if x["mode"] == "v2" and x["kind"] == "rl"]
    assert len(v2) == 48 and {x["scenario"] for x in v2} == {"main"}
    val = [x for x in u if x["block"] == "validation"]
    assert len(val) == 18 and e["validation_episodes_per_unit"] == 8
    assert e["n_episodes"] == 162 * 40 + 18 * 8
    # no Phase C evaluation seed anywhere in the file
    txt = V.JOBS_V3.read_text(encoding="utf-8")
    assert not any(f'"{s}"' in txt or f" {s}," in txt or f" {s}\n" in txt for s in range(10001, 10021))


@pytest.mark.req("FR-10", "FR-13")
def test_v2_models_are_the_phase_c_ones():
    pc = {m["name"]: m for m in json.load(open(REPO / "rl/results/real_plan_study/phase_c/jobs.json", encoding="utf-8"))
          ["select_stage"]["models"]}
    for m in jobs()["v2_models"]:
        assert m["model_sha256"] == pc[m["name"]]["model_sha256"] and m["model_path"] == pc[m["name"]]["model_path"]


@pytest.mark.req("FR-13", "NFR-04")
def test_references_hashed():
    j = jobs()
    assert V.PE.file_sha256(REPO / j["gate"]["mac_reference"]) == j["gate"]["mac_reference_sha256"]
    assert V.PE.file_sha256(REPO / j["train"]["mac_smoke_reference"]) == j["train"]["mac_smoke_reference_sha256"]


@pytest.mark.req("FR-12")
def test_non_dry_seed_guard_uses_frozen_list():
    V.check_seed(20001, dry_run=False)
    V.check_seed(101, dry_run=False)
    for s in (20021, 30000, 10005):
        with pytest.raises(V.SeedError):
            V.check_seed(s, dry_run=False)


@pytest.mark.req("FR-13")
def test_tampered_jobs_refused(tmp_path):
    p = tmp_path / "jobs_v3.json"
    shutil.copy(V.JOBS_V3, p)
    p.write_text(p.read_text(encoding="utf-8").replace("20020", "20021"), encoding="utf-8", newline="\n")
    with pytest.raises(V.SeedError):
        V.check_seed(20001, dry_run=False, jobs_path=p)


@pytest.mark.parametrize("args,msg", [
    (["--stage", "v3train", "--dry-run-allow-cpu"], "refused without --dry-run"),
    (["--stage", "v3train", "--steps", "1000"], "dry-run only"),
    (["--stage", "v3eval", "--push-branch", "x"], "dry-run only"),
    (["--stage", "v3eval", "--dry-run"], "other than kaggle-runs"),
    (["--stage", "v3eval", "--dry-run", "--push-branch", "d", "--lane", "3", "--lanes", "3"], "--lanes"),
])
@pytest.mark.req("FR-13")
def test_runner_cli_refusals(args, msg):
    r = subprocess.run([sys.executable, str(RUNNER), *args], capture_output=True, text=True)
    assert r.returncode != 0 and msg in (r.stderr + r.stdout)

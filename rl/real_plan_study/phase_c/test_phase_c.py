"""
test_phase_c.py — tests of the Phase C code (no evaluation-seed episode is simulated here).

* Seed guards (STEP 4 hard assertion): dry run refuses every seed >= 10000; outside a dry run a
  seed >= 10000 is allowed only from the FROZEN jobs.json; the runner's Session takes its
  evaluation seeds only from jobs.json and refuses dry-run seeds >= 10000.
* make_jobs reproduces jobs.json byte for byte (needs a kaggle-runs checkout: $KAGGLE_RUNS).
* pc_select: eligibility, Pareto non-dominance, ties, the k <= 3 cut.
* analyze_phase_c on SYNTHETIC data (every number fabricated, marked TEST, written to pytest's
  tmp_path only, never committed): C1/C2/C3 logic, Bonferroni level, paired t CI, Clopper-Pearson
  against hand-computed values, failure criteria, seed robustness.

Run: rl/venv/bin/python -m pytest -q rl/real_plan_study/phase_c/test_phase_c.py
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "rl" / "cloud"))
os.environ.setdefault("SUMO_HOME", "/Library/Frameworks/EclipseSUMO.framework/Versions/Current/EclipseSUMO/share/sumo")

import pc_episode as PE          # noqa: E402
import pc_select as SEL          # noqa: E402
import analyze_phase_c as AN     # noqa: E402


# ── seed guards ─────────────────────────────────────────────────────────────────────────────────
@pytest.mark.req("FR-12")
def test_dry_run_refuses_every_seed_at_or_above_10000():
    for s in (10000, 10001, 10020, 10021, 1_100_005):
        with pytest.raises(PE.SeedError):
            PE.check_seed(s, dry_run=True)
    for s in (101, 102, 4101, 9999):
        PE.check_seed(s, dry_run=True)


@pytest.mark.req("FR-12")
def test_non_dry_allows_only_frozen_eval_seeds():
    for s in range(10001, 10021):
        PE.check_seed(s, dry_run=False)
    for s in (10000, 10021, 20000, 1_100_004, 1_100_006):
        with pytest.raises(PE.SeedError):
            PE.check_seed(s, dry_run=False)
    PE.check_seed(1_100_005, dry_run=False)            # the frozen D10 probe seed (jobs.json)
    assert PE.frozen_eval_seeds() == list(range(10001, 10021))


@pytest.mark.req("FR-13")
def test_tampered_jobs_json_is_refused(tmp_path):
    j = json.load(open(PE.JOBS_JSON, encoding="utf-8"))
    j["eval_seeds"] = list(range(10001, 10022))
    p = tmp_path / "jobs.json"
    p.write_text(json.dumps(j), encoding="utf-8", newline="\n")
    with pytest.raises(PE.SeedError):
        PE.frozen_eval_seeds(p)
    with pytest.raises(PE.SeedError):
        PE.check_seed(10021, dry_run=False, jobs_path=p)


@pytest.mark.req("FR-13", "NFR-04", "NFR-05")
def test_frozen_jobs_hash_matches_file():
    assert PE.file_sha256(PE.JOBS_JSON) == PE.FROZEN_JOBS_SHA256


def _runner_args(extra):
    import phase_c_kaggle as R
    import argparse
    ns = argparse.Namespace(stage="eval", lane=0, lanes=1, parallel=1, budget_h=12, margin_min=30,
                            hard_stop_min=15, poll_s=1, work="/nonexistent", status_dir=None,
                            push_branch="kaggle-runs", sumo_home=None, dry_run=False,
                            dry_run_allow_cpu=False, dry_run_seeds=None, dry_run_units=None,
                            dry_run_models=None, gate_reference=None, _sumo={"how": "test"})
    for k, v in extra.items():
        setattr(ns, k, v)
    return R, ns


@pytest.mark.req("FR-12")
def test_runner_session_seeds(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "dummy-not-used")
    R, a = _runner_args({"work": str(tmp_path)})
    monkeypatch.setattr(R.PC, "env_info", lambda s: {"git_head": "test"})
    S = R.Session(a, tmp_path / "log", 0.0)              # non-dry: seeds from the frozen jobs.json
    assert S.eval_seeds == list(range(10001, 10021))
    R, a = _runner_args({"work": str(tmp_path), "dry_run": True, "push_branch": "x",
                         "dry_run_seeds": "101,102"})
    assert R.Session(a, tmp_path / "log", 0.0).eval_seeds == [101, 102]
    R, a = _runner_args({"work": str(tmp_path), "dry_run": True, "push_branch": "x",
                         "dry_run_seeds": "101,10001"})
    with pytest.raises(PE.SeedError):
        R.Session(a, tmp_path / "log", 0.0)


@pytest.mark.req("FR-13")
def test_runner_cli_refusals():
    py = sys.executable
    script = str(REPO / "rl" / "cloud" / "phase_c_kaggle.py")
    for args, msg in ((["--dry-run-allow-cpu"], "refused without --dry-run"),
                      (["--gate-reference", "x.csv"], "dry-run only"),
                      (["--push-branch", "other"], "dry-run only"),
                      (["--dry-run", "--push-branch", "kaggle-runs"], "other than kaggle-runs")):
        r = subprocess.run([py, script] + args, capture_output=True, text=True)
        assert r.returncode != 0 and msg in (r.stderr + r.stdout), (args, r.stderr[-300:])


@pytest.mark.req("FR-12")
def test_child_episode_refuses_eval_seed_in_dry_run():
    spec = {"kind": "baseline", "ctrl": "fixed", "design": "v2", "scenario": "main", "density": "1x",
            "seed": 10001, "window": "0809"}
    with pytest.raises(PE.SeedError):
        PE.run_spec(spec, None, dry_run=True)


@pytest.mark.skipif(not os.environ.get("KAGGLE_RUNS"), reason="needs $KAGGLE_RUNS checkout of kaggle-runs")
@pytest.mark.req("FR-13", "NFR-04")
def test_make_jobs_reproduces_frozen_file(tmp_path):
    out = tmp_path / "jobs.json"
    subprocess.run([sys.executable, str(HERE / "make_jobs.py"), "--kaggle-runs", os.environ["KAGGLE_RUNS"],
                    "--out", str(out)], check=True, capture_output=True)
    assert out.read_bytes() == PE.JOBS_JSON.read_bytes()


@pytest.mark.req("FR-13")
def test_jobs_structure():
    j = json.load(open(PE.JOBS_JSON, encoding="utf-8"))
    assert j["n_units"] == len(j["units"]) == 402 and j["n_episodes"] == 16080
    assert j["episodes_per_unit"] == 40 and j["windows"] == ["0809", "1700"]
    assert len({u["unit"] for u in j["units"]}) == 402
    assert [u["order"] for u in j["units"]] == list(range(402))
    # every lane of 3 gets baselines and both v2 arms
    for k in range(3):
        mine = [u for u in j["units"] if u["order"] % 3 == k]
        kinds = {(u["kind"], u["design"], u.get("arm")) for u in mine}
        assert {("baseline", "v2", None), ("rl", "v2", "eps"), ("rl", "v2", "faithful")} <= kinds
    s = j["select_stage"]
    assert all(x < 10000 for x in s["validation"]["seeds"]) and s["collapse_probe"]["seed"] == 1_100_005
    assert s["n_validation_episodes"] == 272 and s["n_probe_episodes"] == 32


# ── pc_select ───────────────────────────────────────────────────────────────────────────────────
def _m(name, car, tram, g=0, c=0, t=0, col=0):
    return {"name": name, "car": car, "tram": tram, "gridlocks": g, "collisions": c, "teleports": t,
            "collapsed": col}


@pytest.mark.req("FR-16")
def test_select_eligibility_and_pareto():
    base = [{"name": "replica:3:20", "car": 24.392, "tram": 5.180},
            {"name": "mp:headlink", "car": 22.386, "tram": 5.511}]
    ms = [_m("a", 20.0, 6.0),            # non-dominated (lower car than both)
          _m("b", 21.0, 7.0),            # dominated by a
          _m("c", 30.0, 4.0),            # non-dominated (lowest tram)
          _m("d", 10.0, 1.0, g=1),       # gridlock -> ineligible (would dominate all)
          _m("e", 10.0, 1.0, c=1),       # collision -> ineligible
          _m("f", 10.0, 1.0, t=1),       # teleport -> ineligible
          _m("g", 10.0, 1.0, col=1),     # collapsed -> ineligible
          _m("h", 23.0, 5.3)]            # dominated by mp? no (tram 5.3<5.511, car 23>22.386); by replica? no
    r = SEL.select_arm(ms, base)
    by = {m["name"]: m for m in r["models"]}
    assert [n for n in "abcdefgh" if by[n]["eligible"]] == ["a", "b", "c", "h"]
    assert by["b"]["dominated_by"] == "a" and by["b"]["non_dominated"] == 0
    assert by["h"]["non_dominated"] == 1 and by["a"]["non_dominated"] == 1 and by["c"]["non_dominated"] == 1
    assert r["candidates"] == ["a", "h", "c"] and r["k"] == 3


@pytest.mark.req("FR-16")
def test_select_baseline_dominates_and_ties_and_cut():
    base = [{"name": "mp:headlink", "car": 20.0, "tram": 5.0}]
    # x is dominated by the baseline; y ties the baseline exactly -> not dominated
    r = SEL.select_arm([_m("x", 21.0, 5.0), _m("y", 20.0, 5.0)], base)
    assert r["candidates"] == ["y"]
    # 5 non-dominated on a front; cut to 3 by car, ties by tram then name
    ms = [_m("m1", 10, 9), _m("m2", 11, 8), _m("m3", 11, 8), _m("m0", 11, 8), _m("m5", 13, 6)]
    r = SEL.select_arm(ms, [])
    assert r["n_non_dominated"] == 5 and r["candidates"] == ["m1", "m0", "m2"]
    assert {m["name"] for m in r["models"] if m["cut_by_k"]} == {"m3", "m5"}
    # none eligible -> k = 0
    assert SEL.select_arm([_m("z", 1, 1, g=2)], base)["k"] == 0


@pytest.mark.req("FR-16")
def test_validation_summary_and_alternation():
    rows = [{"car_e3": 10, "tram_delay": 2, "gridlock": 0, "coll_normal": 0, "teleports": 0, "coll_internal": 1},
            {"car_e3": 20, "tram_delay": 4, "gridlock": 1, "coll_normal": 2, "teleports": 0, "coll_internal": 0}]
    s = SEL.validation_summary(rows)
    assert (s["car"], s["tram"], s["gridlocks"], s["collisions"], s["internal_collisions"]) == (15, 3, 1, 2, 1)
    assert SEL.alternation_share(20, 19) == 0.95 and SEL.alternation_share(0, 0) is None


# ── analysis on SYNTHETIC (TEST) data ───────────────────────────────────────────────────────────
SEEDS = list(range(10001, 10021))
WINDOWS = ["0809", "1700"]
ALT = np.array([1.0, -1.0] * 20)          # mean 0, sd(ddof 1) = sqrt(40/39)


def _write_unit(root: Path, label, design, arm, scen, dens, car, tram, grid):
    unit = f"{label}__{scen}_{dens}"
    d = root / "units" / unit
    d.mkdir(parents=True)
    rows = []
    i = 0
    for s in SEEDS:
        for w in WINDOWS:
            rows.append({"TEST": "fabricated synthetic data", "unit": unit, "label": label,
                         "kind": "baseline" if arm is None else "rl", "design": design, "arm": arm,
                         "scenario": scen, "density": dens, "seed": s, "window": w,
                         "car_e3": car[i], "tram_delay": tram[i], "gridlock": int(grid[i]),
                         "coll_normal": 0, "coll_internal": 0, "teleports": 0, "viol_conflict": 0,
                         "viol_g_to_r": 0, "viol_r_to_y": 0, "min_green_viol": 0, "max_green_viol": 0,
                         "force_firings": 0})
            i += 1
    pd.DataFrame(rows).to_csv(d / "episodes.csv", index=False)
    h = hashlib.sha256((d / "episodes.csv").read_bytes()).hexdigest()
    json.dump({"unit": unit, "complete": True, "note": "TEST", "dry_run": True, "n_episodes": 40,
               "cpu": AN.REQUIRED_CPU, "files": {"episodes.csv": h}}, open(d / "MANIFEST.json", "w", encoding="utf-8", newline="\n"))
    return {"unit": unit, "label": label, "kind": "baseline" if arm is None else "rl", "design": design, "arm": arm}


def _dataset(tmp_path, cand_car, cand_tram, cand_grid, cands=("eps_4101",), extra_models=()):
    """Baselines: replica car 20, tram 10; mp car 18, tram 12 (constant, no gridlock).
    Candidate v2_eps_4101 per density: car = replica + cand_car[d] + ALT (so vs replica the paired
    diff is cand_car[d] + ALT), tram = replica tram + cand_tram[d] + ALT, gridlocks cand_grid[d]."""
    root = tmp_path / "TEST_phase_c"
    units = []
    for scen in ("main", "sens"):
        for D in ("1x", "2x", "3x"):
            units.append(_write_unit(root, "replica-3-20", "v2", None, scen, D, np.full(40, 20.0), np.full(40, 10.0), np.zeros(40)))
            units.append(_write_unit(root, "mp-headlink", "v2", None, scen, D, np.full(40, 18.0), np.full(40, 12.0), np.zeros(40)))
            g = np.zeros(40)
            g[:cand_grid[D]] = 1
            units.append(_write_unit(root, "v2_eps_4101", "v2", "eps", scen, D, 20.0 + cand_car[D] + ALT,
                                     10.0 + cand_tram[D] + ALT, g))
            for lab in extra_models:
                units.append(_write_unit(root, lab, lab.split("_")[0], lab.split("_")[1], scen, D,
                                         np.full(40, 25.0), np.full(40, 9.0), np.zeros(40)))
    jobs = {"episodes_per_unit": 40, "units": units}
    (root / "select").mkdir(parents=True)
    k = len(cands)
    sel = {"dry_run": True, "note": "TEST", "arms": {
        "eps": {"candidates": list(cands), "k": k}, "faithful": {"candidates": [], "k": 0}}}
    json.dump(sel, open(root / "select" / "SELECTION.json", "w", encoding="utf-8", newline="\n"))
    jp = tmp_path / "jobs_TEST.json"
    json.dump(jobs, open(jp, "w", encoding="utf-8", newline="\n"))
    return root, jp


@pytest.mark.req("FR-17")
def test_paired_ci_hand_computed():
    df = pd.DataFrame([{"label": L, "scenario": "main", "density": "1x", "seed": s, "window": w,
                        "car_e3": v, "tram_delay": 0.0, "gridlock": 0}
                       for L, vals in (("A", 1.0 + ALT), ("B", np.zeros(40)))
                       for (s, w), v in zip([(s, w) for s in SEEDS for w in WINDOWS], vals)])
    m, lo, hi, n = AN.paired(df, "A", "B", "main", "1x", "car_e3", 0.95)
    sd = math.sqrt(40 / 39)                     # hand: alternating +-1 around mean 1
    hw = 2.02269092 * sd / math.sqrt(40)   # t_{39, 0.975} (table value 2.0227)
    assert n == 40 and abs(m - 1.0) < 1e-12 and abs(hi - (1 + hw)) < 1e-7 and abs(lo - (1 - hw)) < 1e-7
    assert abs(hw - 0.323890) < 1e-5


@pytest.mark.req("FR-17")
def test_clopper_pearson_hand_values():
    # k = 0, n = 40: upper = 1 - 0.025^(1/40) = 0.08811
    assert AN.cp(0, 40) == (0.0, round(1 - 0.025 ** (1 / 40), 4)) == (0.0, 0.0881)
    # k = n = 40: lower = 0.025^(1/40) = 0.91189
    assert AN.cp(40, 40) == (round(0.025 ** (1 / 40), 4), 1.0) == (0.9119, 1.0)
    # k = 20, n = 40: textbook exact interval (0.3380, 0.6620)
    lo, hi = AN.cp(20, 40)
    assert abs(lo - 0.3380) < 1e-4 and abs(hi - 0.6620) < 1e-4
    # k = 1, n = 1 and degenerate n = 0
    assert AN.cp(1, 1) == (0.025, 1.0)


@pytest.mark.req("FR-17")
def test_conditions_and_bonferroni(tmp_path):
    # Candidate vs replica (paired diffs): car mean +0.12 +- ALT, tram mean -1 +- ALT.
    # Hand: half-width at k=1 (t_{39,.975}=2.0227): 0.32389 -> car hi 0.44389 < 0.5 -> C1 PASS;
    #       at k=3 (level 0.98333, t_{39,.991667}=2.5017): 0.40059 -> car hi 0.52059 -> C1 FAIL.
    car = {"1x": 0.12, "2x": 0.12, "3x": 5.0}
    tram = {"1x": -1.0, "2x": 0.2, "3x": -1.0}       # 2x: tram hi > 0 -> C2 FAIL
    grid = {"1x": 0, "2x": 0, "3x": 3}               # 3x: 3 > 0 -> C3 FAIL vs replica
    root, jp = _dataset(tmp_path, car, tram, grid)
    out = tmp_path / "TEST_out"
    fc = AN.main(["--data", str(root), "--jobs", str(jp), "--out", str(out)])
    d = pd.read_csv(out / "decisions.csv")
    r = lambda sc, D, c: d[(d.scenario == sc) & (d.density == D) & (d.comparison == c)].iloc[0]   # noqa: E731
    h1 = r("main", "1x", "H1")
    assert h1.role == "confirmatory" and abs(h1.level - 0.95) < 1e-12
    assert abs(h1.car_hi - (0.12 + 0.323890)) < 1e-5 and h1.C1 and h1.C2 and h1.C3 and h1.dominates
    assert not r("main", "1x", "H1rev").dominates
    h12 = r("main", "2x", "H1")
    assert h12.C1 and not h12.C2 and h12.C3 and not h12.dominates
    h13 = r("main", "3x", "H1")
    assert h13.role == "descriptive" and not h13.C1 and h13.grid_X == 3 and not h13.C3
    # H2 vs mp (mp car 18, tram 12): car diff = 2.12 -> C1 fail; reverse: mp - cand car = -2.12 -> C1
    # pass, tram diff mp - cand = +3 at 1x -> C2 fail -> H2rev not dominating at 1x
    h2 = r("main", "1x", "H2")
    assert not h2.C1 and h2.C2 and not h2.dominates
    assert r("sens", "1x", "H1").role == "secondary"
    # failure criteria: H1 passes at main 1x -> (ii) False; (iii) False
    assert fc["k"] == 1 and fc["i_no_candidate"] is False and fc["ii_no_H1_or_H2"] is False
    assert fc["iii_reverse_everywhere"] is False and fc["rl_failure"] is False
    # 3x: candidate has more gridlocks than mp -> information-parity caveat flagged
    assert bool(r("main", "3x", "H2").caveat_info_parity)
    # Bonferroni: the same data with k = 3 candidates (two extra eligible names) fails C1
    shutil.rmtree(out)
    sel = json.load(open(root / "select" / "SELECTION.json", encoding="utf-8"))
    sel["arms"]["eps"]["candidates"] = ["eps_4101", "eps_4102", "eps_4103"]
    sel["arms"]["eps"]["k"] = 3
    json.dump(sel, open(root / "select" / "SELECTION.json", "w", encoding="utf-8", newline="\n"))
    AN.main(["--data", str(root), "--jobs", str(jp), "--out", str(out)])
    d = pd.read_csv(out / "decisions.csv")
    h1 = d[(d.candidate == "v2_eps_4101") & (d.scenario == "main") & (d.density == "1x") & (d.comparison == "H1")].iloc[0]
    assert abs(h1.level - (1 - 0.05 / 3)) < 1e-12
    assert 0.5 < h1.car_hi < 0.55 and not h1.C1 and not h1.dominates
    assert "DRY/TEST DATA" in (out / "RESULTS_PHASE_C.md").read_text(encoding="utf-8")


@pytest.mark.req("FR-17")
def test_failure_criteria_reverse_and_none(tmp_path):
    # candidate clearly worse than the replica on car and tram at 1x and 2x -> H1rev everywhere
    car = {"1x": 5.0, "2x": 5.0, "3x": 5.0}
    tram = {"1x": 3.0, "2x": 3.0, "3x": 3.0}
    root, jp = _dataset(tmp_path, car, tram, {"1x": 0, "2x": 0, "3x": 0})
    fc = AN.main(["--data", str(root), "--jobs", str(jp), "--out", str(tmp_path / "o1")])
    assert fc["ii_no_H1_or_H2"] is True and fc["iii_reverse_everywhere"] is True and fc["rl_failure"]
    # k = 0 -> criterion (i), no tests
    sel = json.load(open(root / "select" / "SELECTION.json", encoding="utf-8"))
    sel["arms"]["eps"] = {"candidates": [], "k": 0}
    json.dump(sel, open(root / "select" / "SELECTION.json", "w", encoding="utf-8", newline="\n"))
    fc = AN.main(["--data", str(root), "--jobs", str(jp), "--out", str(tmp_path / "o2")])
    assert fc["i_no_candidate"] is True and fc["rl_failure"] is True
    assert "No eligible RL candidate" in (tmp_path / "o2" / "RESULTS_PHASE_C.md").read_text(encoding="utf-8")


@pytest.mark.req("FR-17")
def test_seed_robustness_and_missing_units(tmp_path):
    car = {"1x": 0.12, "2x": 0.12, "3x": 0.12}
    tram = {"1x": -1.0, "2x": -1.0, "3x": -1.0}
    root, jp = _dataset(tmp_path, car, tram, {"1x": 0, "2x": 0, "3x": 0})
    # per seed-window vs replica: d_car = 0.12 +- 1 -> < 0.5 at the 20 "-1" episodes only (1.12 fails);
    # d_tram = -1 +- 1 -> -2 or 0 -> < 0 at 20 episodes (same ones); C3 all -> all_frac 0.5
    shutil.rmtree(root / "units" / "fixed__main_1x", ignore_errors=True)
    j = json.load(open(jp, encoding="utf-8"))
    j["units"].append({"unit": "fixed__main_1x", "label": "fixed", "kind": "baseline", "design": "v2", "arm": None})
    json.dump(j, open(jp, "w", encoding="utf-8", newline="\n"))
    out = tmp_path / "o"
    AN.main(["--data", str(root), "--jobs", str(jp), "--out", str(out)])
    sr = pd.read_csv(out / "seed_robustness.csv")
    r = sr[(sr.model == "v2_eps_4101") & (sr.scenario == "main") & (sr.density == "1x") & (sr.comparison == "H1")].iloc[0]
    assert (r.n, r.C1_frac, r.C2_frac, r.C3_frac, r.all_frac) == (40, 0.5, 0.5, 1.0, 0.5)
    st = pd.read_csv(out / "cpu.csv")
    assert st[st.unit == "fixed__main_1x"].reason.iloc[0] == "missing"
    # tampering with a unit file breaks its manifest -> unit reported, not used
    p = root / "units" / "mp-headlink__main_2x" / "episodes.csv"
    p.write_text(p.read_text(encoding="utf-8").replace("18.0", "17.0", 1), encoding="utf-8", newline="\n")
    AN.main(["--data", str(root), "--jobs", str(jp), "--out", str(out)])
    st = pd.read_csv(out / "cpu.csv")
    assert "sha256" in st[st.unit == "mp-headlink__main_2x"].reason.iloc[0]


@pytest.mark.req("FR-16")
def test_probe_compare_logic():
    stored = {"checkpoint": "final.zip", "decisions": "10", "applied_a0": "5", "applied_a1": "5",
              "applied_a2": "0", "applied_a3": "0", "applied_a4": "0", "raw_top_share": "1.0",
              "exec_top_share": "0.5", "collapsed": "0", "collapsed_raw": "1", "car_e3": "12.5",
              "tram_delay": "3.0", "gridlock": "0", "maxred_firings": "2"}
    row = {**{f"raw_a{i}": v for i, v in enumerate((0, 0, 0, 0, 10))},
           **{f"exec_a{i}": v for i, v in enumerate((5, 5, 0, 0, 0))},
           "car_e3": 12.5, "tram_delay": 3.0, "gridlock": 0, "maxred_firings": 2}
    import phase_c_kaggle as R
    assert SEL.probe_diffs(stored, SEL.probe_from_row(row), R.as_cell) == {}
    row["exec_a0"], row["exec_a1"] = 10, 0
    d = SEL.probe_diffs(stored, SEL.probe_from_row(row), R.as_cell)
    assert set(d) == {"applied_a0", "applied_a1", "exec_top_share", "collapsed"}

"""
test_analyze_v3.py — tests of analyze_v3.py (pytest, no SUMO). EXPLORATORY (Amendment 5).

All v3 data used here is SYNTHETIC: every number is fabricated by this file, written to pytest's
temporary directory in the exact layout the v3 runner pushes (rl/cloud/v3_kaggle.push_unit: the same
writers write_csv / write_greens_gz / write_fx_gz and the same MANIFEST fields), and is never
written into the repository. No real v3eval output is read.

(a) the Phase C statistics, run through the reused functions, reproduce the committed Phase C
    results byte for byte (analyze_phase_c + supplement_phase_c; and pc_select reproduces
    SELECTION.json from the committed select-stage episodes);
(b) the guards trigger: Phase C seeds, unlisted seeds, wrong jobs sha256 (file and plan), missing
    unit, duplicate unit, duplicate episode, extra unit, wrong episode count, baseline mismatch;
(c) the forced-green diagnostics on a hand-built fixture with known answers;
plus an end-to-end run on a complete synthetic layout (with and without candidates).
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_v3 as AV                              # noqa: E402  (sets sys.path)
import analyze_phase_c as AN                         # noqa: E402
import pc_select as SEL                              # noqa: E402
import supplement_phase_c as SUP                     # noqa: E402
import phase_c_kaggle as PCK                         # noqa: E402  (runner writers)
import v3_kaggle as K                                # noqa: E402  (runner writer for forced greens)

REPO = AV.REPO
PC_DIR = REPO / "rl" / "results" / "real_plan_study" / "phase_c"
CPU = AN.REQUIRED_CPU
FAKE_SHA = "f" * 64                                  # SYNTHETIC model hash


# ── synthetic fixture in the runner's format ────────────────────────────────────────────────────
def _row(u: dict, d: str, seed: int, w: str, rng, val_override=None) -> tuple[dict, list, list]:
    """One SYNTHETIC episode: (row, greens, fx) shaped like v3_episode.run_spec's output."""
    ident = {"unit": u["unit"], "label": u["label"], "kind": u["kind"], "mode": u["mode"],
             "train_seed": u.get("train_seed"), "scenario": u["scenario"], "density": d, "seed": seed,
             "window": w, "block": u["block"]}
    car = float(round(rng.uniform(15, 60), 2))
    tram = float(round(rng.uniform(2, 30), 2))
    grid = int(rng.random() < 0.1)
    if val_override is not None:
        car, tram, grid = val_override
    row = {"n_scheduled_cars": 966, "n_arrived_cars": 900, "arrived_frac": 0.93, "gridlock": grid,
           "car_e3": car, "tram_delay": tram, "tram_n": 10, "n_arrived_trams": 10,
           "total_delay_s": 1000.0, "delay_zone_completed": 900.0, "delay_elsewhere_completed": 50.0,
           "delay_unfinished": 50.0, "delay_backlog": 0.0,
           "coll_normal": int(rng.random() < 0.05), "coll_internal": int(rng.integers(0, 3)),
           "teleports": int(rng.random() < 0.05), "viol_conflict": 0, "viol_g_to_r": 0, "viol_r_to_y": 0,
           "min_green_viol": int(rng.random() < 0.02), "max_green_viol": 0, "truncated_greens": 1,
           "n_greens": 150, "decisions": 400, "force_firings": int(rng.integers(0, 2)),
           "design": "v2", "maxred_enforced": int(u["kind"] == "rl"), "backlog_end": 0, "t_end": 3600.0}
    mr = [int(x) for x in rng.integers(0, 4, 4)] if u["kind"] == "rl" else [0, 0, 0, 0]
    row.update({f"maxred_firings_P{i + 1}": mr[i] for i in range(4)}, maxred_firings=sum(mr))
    greens, fx = [], []
    t = 0
    for _ in range(4):
        greens.append({"phase": "P1", "start": t, "dur": 20, "end": t + 20})
        t += 26
    if u["mode"] == "v3":
        ends = ["gap", "max", "tram_force", "other", "episode_end"]
        for _ in range(int(rng.integers(0, 4))):
            ph = ["P1", "P2", "P3", "P4"][int(rng.integers(0, 4))]
            act = int(rng.choice([8, 13, 18, 23, 30]))
            ext = (act - 8) // 5 if act != 30 else 5
            e = ends[int(rng.integers(0, 5))]
            fx.append({"phase": ph, "start": t, "actuated_s": act, "end": e, "extensions": ext})
            greens.append({"phase": ph, "start": t, "dur": act + int(rng.integers(0, 6)), "end": t + act})
            t += 40
        cnt = {k: sum(1 for g in fx if g["end"] == k) for k in ends}
        row.update({"forced_green": "actuated", "fx_starts": len(fx),
                    "fx_ext_points": sum(g["extensions"] for g in fx),
                    "fx_extended": sum(1 for g in fx if g["extensions"] > 0),
                    **{f"fx_end_{k}": v for k, v in cnt.items()},
                    "fx_actuated_s_total": sum(g["actuated_s"] for g in fx),
                    "fx_actuated_s_mean": round(sum(g["actuated_s"] for g in fx) / len(fx), 3) if fx else "",
                    "n_fx_forced_decisions": sum(g["extensions"] for g in fx)})
    return {**ident, **row}, greens, fx


def write_unit(root: Path, u: dict, specs: list[tuple], res: dict, model_sha):
    """Same files and MANIFEST fields as v3_kaggle.push_unit (SYNTHETIC content)."""
    d = root / "units" / u["unit"]
    d.mkdir(parents=True)
    PCK.write_csv(d / "episodes.csv", [res[s]["row"] for s in specs])
    PCK.write_greens_gz(d / "greens.csv.gz", [(s[0], s[2], s[3], res[s]["greens"]) for s in specs])
    if u["mode"] == "v3":
        K.write_fx_gz(d / "forced_greens.csv.gz", [(s[0], s[2], s[3], res[s]["fx"]) for s in specs])
    man = {"unit": u["unit"], "complete": True, "exploratory": True, "dry_run": False,
           "note": "SYNTHETIC TEST FIXTURE", "n_episodes": len(specs), "block": u["block"],
           "seeds": sorted({s[2] for s in specs}), "windows": sorted({s[3] for s in specs}),
           "label": u["label"], "kind": u["kind"], "mode": u["mode"], "scenario": u["scenario"],
           "density": u["density"], "ctrl": u.get("ctrl"), "model": u.get("model", {}), "model_sha256": model_sha,
           "cpu": CPU, "lane": 0, "lanes": 3, "session_stamp": "TEST", "wall_s": 1.0, "code_head": "TEST",
           "jobs_sha256": AV.V.FROZEN_JOBS_V3_SHA256,
           "files": {p.name: AV.sha256(p) for p in sorted(d.iterdir())}}
    PCK.jdump(man, d / "MANIFEST.json")


def refresh_manifest(d: Path, **upd):
    m = json.load(open(d / "MANIFEST.json", encoding="utf-8"))
    m["files"] = {p.name: AV.sha256(p) for p in sorted(d.iterdir()) if p.name != "MANIFEST.json"}
    m.update(upd)
    PCK.jdump(m, d / "MANIFEST.json")


def build_fixture(root: Path, good: dict | None = None, seed: int = 0) -> dict:
    """A complete SYNTHETIC v3_exploratory layout for all 180 units of the frozen jobs_v3.json.
    good: {run: (car, tram)} validation means for models that should be eligible (0 gridlocks)."""
    rng = np.random.default_rng(seed)
    good = good or {}
    jobs = json.load(open(AV.JOBS, encoding="utf-8"))
    ev = jobs["eval"]
    fz = {"val__replica-3-20": (24.392, 5.18, 0), "val__mp-headlink": (22.386, 5.511, 0)}
    models = {r["run"]: {"model_path": f"x/{r['run']}/final.zip", "model_sha256": FAKE_SHA} for r in jobs["train"]["runs"]}
    for u in ev["units"]:
        if u["block"] == "validation":
            v = ev["validation"]
            keys = [(d, s, w) for d in v["densities"] for s in v["seeds"] for w in v["windows"]]
        else:
            keys = [(u["density"], s, w) for s in ev["eval_seeds"] for w in ev["windows"]]
        specs, res = [], {}
        for d, s, w in keys:
            ov = None
            if u["unit"] in fz:
                ov = fz[u["unit"]]
            elif u["block"] == "validation":
                run = u["model"]["run"]
                ov = (*good[run], 0) if run in good else (float(rng.uniform(30, 90)), 5.0, int(rng.random() < 0.7))
            row, greens, fx = _row(u, d, s, w, rng, ov)
            tag = f"{u['label']}__{u['scenario']}_{d}_{s}_{w}"
            specs.append((tag, d, s, w))
            res[specs[-1]] = {"row": row, "greens": greens, "fx": fx}
        src = u.get("model", {}).get("source")
        msha = FAKE_SHA if src == "v3_train" else u.get("model", {}).get("model_sha256")
        write_unit(root, u, specs, res, msha)
    for r in jobs["train"]["runs"]:
        d = root / "train" / r["run"]
        d.mkdir(parents=True)
        pd.DataFrame([{"checkpoint": "ck_190000.zip", "collapsed": 0, "alternation_share": 0.5, "alternation_like": 0},
                      {"checkpoint": "final.zip", "collapsed": 0, "alternation_share": 0.61, "alternation_like": 0}]
                     ).to_csv(d / "collapse.csv", index=False)
        json.dump({"files": {"collapse.csv": AV.sha256(d / "collapse.csv"), "final.zip": FAKE_SHA}},
                  open(d / "MANIFEST.json", "w", encoding="utf-8", newline="\n"))
    (root / "eval").mkdir()
    json.dump({"frozen": True, "models": models}, open(root / "eval" / "MODELS.json", "w", encoding="utf-8", newline="\n"))
    return jobs


@pytest.fixture(scope="module")
def fixture_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("v3_synthetic")
    build_fixture(root)
    return root


@pytest.fixture
def data(fixture_root, tmp_path):
    d = tmp_path / "data"
    shutil.copytree(fixture_root, d)
    return d


# ── (a) Phase C reproduced byte for byte through the reused functions ───────────────────────────
PC_FILES = ["cpu.csv", "decisions.csv", "eps_vs_faithful.csv", "failure_criteria.json", "gridlock_by_density.csv",
            "per_episode.csv", "safety.csv", "seed_robustness.csv", "summary.csv", "v1_vs_v2.csv",
            "RESULTS_PHASE_C.md"]


@pytest.mark.req("FR-17", "NFR-04")
def test_a_phase_c_outputs_reproduced_byte_for_byte(tmp_path):
    AN.main(["--data", str(PC_DIR), "--out", str(tmp_path)])
    SUP.main(["--out", str(tmp_path)])           # RESULTS_PHASE_C.md was supplemented after the analyzer
    for f in PC_FILES:
        assert (tmp_path / f).read_bytes() == (PC_DIR / f).read_bytes(), f


@pytest.mark.req("FR-16", "NFR-04")
def test_a_phase_c_selection_reproduced_by_reused_rule():
    """pc_select (reused by analyze_v3.selection) + the select-stage baseline tolerance reproduce
    the committed SELECTION.json from the committed select-stage episodes."""
    sel = json.load(open(PC_DIR / "select" / "SELECTION.json", encoding="utf-8"))
    rows = pd.read_csv(PC_DIR / "select" / "select_episodes.csv", dtype={"window": str}).to_dict("records")
    fz = PCK.frozen_baseline_means()
    bas = []
    for b in sel["baselines"]:
        vs = SEL.validation_summary([r for r in rows if r["unit"] == b["name"]])
        assert {"name": b["name"], **vs} == b
        f = fz[b["name"]]
        assert not (abs(vs["car"] - f["car"]) > 5e-4 or abs(vs["tram"] - f["tram"]) > 5e-4)
        bas.append({"name": b["name"], "car": vs["car"], "tram": vs["tram"]})
    for arm in ("eps", "faithful"):
        ms = []
        for m in sel["arms"][arm]["models"]:
            vs = SEL.validation_summary([r for r in rows if r["unit"] == m["name"]])
            ms.append({"name": m["name"], **vs, **{k: m[k] for k in ("collapsed", "collapsed_source",
                                                                    "alternation_like", "alternation_share")}})
        assert SEL.select_arm(ms, bas) == sel["arms"][arm]
    assert sel["k_primary"] == 0


@pytest.mark.req("FR-17")
def test_a_reused_objects_are_phase_c_objects():
    assert AV.AN.cond is AN.cond and AV.AN.cp is AN.cp and AV.AN.paired is AN.paired
    assert AV.SEL.select_arm is SEL.select_arm and AN.C1_MARGIN == 0.5
    assert AN.level_for(3) == 1 - 0.05 / 3


# ── (b) guards ──────────────────────────────────────────────────────────────────────────────────
def _set_seed(d: Path, unit: str, new_seed: int):
    u = d / "units" / unit
    e = pd.read_csv(u / "episodes.csv", dtype={"window": str})
    e.loc[0, "seed"] = new_seed
    e.to_csv(u / "episodes.csv", index=False)
    refresh_manifest(u)


@pytest.mark.req("FR-18")
def test_b_complete_fixture_passes(data):
    jobs = AV.verify_inputs(data)
    assert jobs["eval"]["n_units"] == 180 and jobs["eval"]["n_episodes"] == 6624


@pytest.mark.req("FR-12", "FR-18")
def test_b_phase_c_seed_refused(data):
    _set_seed(data, "fixed__main_1x", 10007)
    with pytest.raises(AV.InputError, match="Phase C evaluation seeds"):
        AV.verify_inputs(data)


@pytest.mark.req("FR-12", "FR-18")
def test_b_unlisted_eval_seed_refused(data):
    _set_seed(data, "fixed__main_1x", 20021)
    with pytest.raises(AV.InputError, match="not listed in the frozen jobs_v3.json"):
        AV.verify_inputs(data)


@pytest.mark.req("FR-18")
def test_b_wrong_jobs_sha256(data, tmp_path):
    bad = tmp_path / "jobs_v3.json"
    bad.write_bytes(AV.JOBS.read_bytes() + b" ")
    with pytest.raises(AV.InputError, match="sha256"):
        AV.verify_inputs(data, bad, AV.PLAN)


@pytest.mark.req("FR-18")
def test_b_wrong_sha256_recorded_in_plan(data, tmp_path):
    plan = tmp_path / "V3_PLAN.md"
    plan.write_text(AV.PLAN.read_text(encoding="utf-8").replace(AV.V.FROZEN_JOBS_V3_SHA256, "0" * 64), encoding="utf-8", newline="\n")
    with pytest.raises(AV.InputError, match="sha256 recorded"):
        AV.verify_inputs(data, AV.JOBS, plan)


@pytest.mark.req("FR-18")
def test_b_missing_unit(data):
    shutil.rmtree(data / "units" / "v3_eps_5107__sens_2x")
    with pytest.raises(AV.InputError, match=r"missing units \(1\).*v3_eps_5107__sens_2x"):
        AV.verify_inputs(data)


@pytest.mark.req("FR-18")
def test_b_duplicate_unit(data):
    shutil.copytree(data / "units" / "mp-headlink__main_3x", data / "units" / "mp-headlink__main_3x_rerun")
    with pytest.raises(AV.InputError, match="duplicate unit mp-headlink__main_3x"):
        AV.verify_inputs(data)


@pytest.mark.req("FR-18")
def test_b_duplicate_episode_within_unit(data):
    u = data / "units" / "v2_eps_4101__main_2x"
    e = pd.read_csv(u / "episodes.csv", dtype={"window": str})
    e.iloc[1] = e.iloc[0]
    e.to_csv(u / "episodes.csv", index=False)
    refresh_manifest(u)
    with pytest.raises(AV.InputError, match="duplicate episodes"):
        AV.verify_inputs(data)


@pytest.mark.req("FR-18")
def test_b_extra_unit(data):
    src = data / "units" / "fixed__main_1x"
    dst = data / "units" / "fixed__main_4x"
    shutil.copytree(src, dst)
    refresh_manifest(dst, unit="fixed__main_4x")
    with pytest.raises(AV.InputError, match="extra units not in jobs_v3.json"):
        AV.verify_inputs(data)


@pytest.mark.req("FR-18")
def test_b_wrong_episode_count(data):
    u = data / "units" / "replica-3-20__sens_1x"
    e = pd.read_csv(u / "episodes.csv", dtype={"window": str})
    e.iloc[:-1].to_csv(u / "episodes.csv", index=False)
    refresh_manifest(u, n_episodes=39)
    with pytest.raises(AV.InputError, match="39 episodes, planned 40"):
        AV.verify_inputs(data)


@pytest.mark.req("FR-18")
def test_b_tampered_file_and_dry_run(data):
    u = data / "units" / "v3_eps_5110__main_1x"
    with open(u / "episodes.csv", "a", encoding="utf-8", newline="\n") as f:
        f.write("\n")
    with pytest.raises(AV.InputError, match="sha256 mismatch"):
        AV.verify_inputs(data)
    refresh_manifest(u, dry_run=True)
    with pytest.raises(AV.InputError, match="dry run"):
        AV.verify_inputs(data)


@pytest.mark.req("FR-18")
def test_b_baseline_mismatch_stops(data):
    u = data / "units" / "val__replica-3-20"
    e = pd.read_csv(u / "episodes.csv", dtype={"window": str})
    e["car_e3"] = 24.5
    e.to_csv(u / "episodes.csv", index=False)
    refresh_manifest(u)
    jobs = AV.verify_inputs(data)
    with pytest.raises(AV.InputError, match="validation baseline check failed"):
        AV.selection(data, jobs)


@pytest.mark.req("FR-18")
def test_b_main_aborts_and_writes_nothing(data, tmp_path):
    shutil.rmtree(data / "units" / "fixed__sens_3x")
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="ABORT"):
        AV.main(["--data", str(data), "--out", str(out)])
    assert not out.exists()


# ── (c) forced-green diagnostics, hand-built fixture with known answers ─────────────────────────
@pytest.mark.req("FR-11")
def test_c_forced_green_diagnostics_known_answers():
    L = "v3_eps_5101"
    ep = pd.DataFrame([
        # main 2x: two episodes, 3 + 1 forced greens
        {"label": L, "scenario": "main", "density": "2x", "seed": 20001, "window": "0809", "fx_starts": 3,
         "fx_ext_points": 8, "maxred_firings_P1": 1, "maxred_firings_P2": 1, "maxred_firings_P3": 0,
         "maxred_firings_P4": 1, "maxred_firings": 3, "fx_end_tram_force": 0},
        {"label": L, "scenario": "main", "density": "2x", "seed": 20002, "window": "0809", "fx_starts": 1,
         "fx_ext_points": 1, "maxred_firings_P1": 0, "maxred_firings_P2": 0, "maxred_firings_P3": 1,
         "maxred_firings_P4": 0, "maxred_firings": 1, "fx_end_tram_force": 1},
        # main 3x: counter says 2 forced greens, only 1 record -> integrity mismatch 1
        {"label": L, "scenario": "main", "density": "3x", "seed": 20001, "window": "1700", "fx_starts": 2,
         "fx_ext_points": 0, "maxred_firings_P1": 2, "maxred_firings_P2": 0, "maxred_firings_P3": 0,
         "maxred_firings_P4": 0, "maxred_firings": 2, "fx_end_tram_force": 0},
        # sens 1x: no forced green
        {"label": L, "scenario": "sens", "density": "1x", "seed": 20003, "window": "0809", "fx_starts": 0,
         "fx_ext_points": 0, "maxred_firings_P1": 0, "maxred_firings_P2": 0, "maxred_firings_P3": 0,
         "maxred_firings_P4": 0, "maxred_firings": 0, "fx_end_tram_force": 0}])
    fx = pd.DataFrame([
        ("main", "2x", 20001, "0809", "P3", 100, 23, "gap", 3),
        ("main", "2x", 20001, "0809", "P4", 300, 30, "max", 5),
        ("main", "2x", 20001, "0809", "P2", 700, 8, "gap", 0),
        ("main", "2x", 20002, "0809", "P3", 900, 13, "tram_force", 1),
        ("main", "3x", 20001, "1700", "P1", 50, 8, "gap", 0),
    ], columns=["scenario", "density", "seed", "window", "phase", "start", "actuated_s", "end", "extensions"])
    fx["label"], fx["tag"] = L, "t"
    greens = pd.DataFrame([
        ("main", "2x", 20001, "0809", "P3", 100, 31),     # continued 8 s after the actuation ended
        ("main", "2x", 20001, "0809", "P4", 300, 30),
        ("main", "2x", 20001, "0809", "P2", 700, 8),
        ("main", "2x", 20002, "0809", "P3", 900, 13),
        ("main", "2x", 20002, "0809", "P1", 0, 40),       # not a forced green
        ("main", "3x", 20001, "1700", "P1", 50, 12),
    ], columns=["scenario", "density", "seed", "window", "phase", "start", "dur"])
    greens["label"] = L
    cells, lens = AV.forced_green_diagnostics(ep, fx, greens)
    c = cells.set_index(["scenario", "density"])
    r = c.loc[("main", "2x")]
    assert r.status == AV.LABEL
    assert (r.episodes, r.forced_greens, r.episodes_with_forced_green, r.fx_starts_sum) == (2, 4, 2, 4)
    assert r.forced_greens_per_episode == 2.0 and r.episodes_fx_count_mismatch == 0
    assert (r.extended_past_8s, r.extended_share, r.extension_decisions, r.fx_ext_points_sum) == (3, 0.75, 9, 9)
    assert (r.end_gap, r.end_max, r.end_tram_force, r.end_other, r.end_episode_end) == (2, 1, 1, 0, 0)
    assert (r.end_gap_share, r.end_max_share, r.end_tram_force_share) == (0.5, 0.25, 0.25)
    assert (r.actuated_s_min, r.actuated_s_p25, r.actuated_s_median, r.actuated_s_p75, r.actuated_s_max) == \
        (8.0, 11.75, 18.0, 24.75, 30.0)
    assert r.actuated_s_mean == 18.5 and r.actuated_s_total == 74.0
    assert (r.green_len_matched, r.green_len_unmatched, r.green_len_median, r.green_len_mean, r.green_len_max) == \
        (4, 0, 21.5, 20.5, 31)
    assert (r.maxred_firings_P1, r.maxred_firings_P2, r.maxred_firings_P3, r.maxred_firings_P4, r.maxred_firings) == \
        (1, 1, 1, 1, 4)
    assert r.fx_end_tram_force_sum == 1
    assert r.tram_delay_during_forced_green == "not recorded"
    assert r.trams_affected_during_forced_green == "not recorded"
    r3 = c.loc[("main", "3x")]
    assert (r3.forced_greens, r3.fx_starts_sum, r3.episodes_fx_count_mismatch) == (1, 2, 1)
    assert r3.green_len_median == 12
    s1 = c.loc[("sens", "1x")]
    assert s1.forced_greens == 0 and np.isnan(s1.extended_share) and np.isnan(s1.end_gap_share)
    assert np.isnan(s1.actuated_s_median) and s1.green_len_matched == 0
    assert ("main", "1x") not in c.index                   # no episodes there -> no row
    lm = lens[(lens.scenario == "main") & (lens.density == "2x")]
    assert sorted(zip(lm.end, lm.actuated_s, lm["count"])) == [("gap", 8, 1), ("gap", 23, 1), ("max", 30, 1),
                                                               ("tram_force", 13, 1)]


# ── end to end on the complete synthetic layout ─────────────────────────────────────────────────
def _read(out: Path, f: str) -> pd.DataFrame:
    assert (out / f).read_text(encoding="utf-8").splitlines()[0] == f"# {AV.LABEL}"
    return pd.read_csv(out / f, comment="#")


@pytest.mark.req("FR-17")
def test_end_to_end_no_candidate(data, tmp_path):
    out = tmp_path / "out"
    sel = AV.main(["--data", str(data), "--out", str(out)])
    assert sel["k_v3"] == 0
    for f in AV.OUTPUT_FILES:
        assert (out / f).exists(), f
    md = (out / "RESULTS_V3.md").read_text(encoding="utf-8")
    assert AV.LABEL in md and "No eligible v3 candidate" in md and "NOT RECORDED in the v3 logs" in md
    assert len(_read(out, "per_episode.csv")) == 40 * (96 + 18 + 48)
    assert _read(out, "decisions.csv").empty
    sr = _read(out, "seed_robustness.csv")
    assert sorted(sr.model.unique()) == [f"v3_eps_{s}" for s in range(5101, 5117)] and (sr.n == 40).all()
    v2p = _read(out, "v3_vs_v2_pooled.csv")
    assert list(v2p.density) == ["1x", "2x", "3x"] and (v2p.v3_eps_n == 640).all() and (v2p.v2_eps_n == 640).all()
    assert (v2p.d_car_e3_n == 40).all() and (v2p.k_eps_phase_c == 0).all()
    fxc = _read(out, "forced_green_cells.csv")
    assert len(fxc) == 6 and (fxc.episodes == 640).all() and (fxc.episodes_fx_count_mismatch == 0).all()
    assert (fxc.green_len_unmatched == 0).all()
    vb = _read(out, "v3_vs_baselines.csv")
    assert set(vb.controller) == {"v3_eps", "fixed", "mp-headlink", "replica-3-20"} and len(vb) == 24


@pytest.mark.req("FR-16", "FR-17")
def test_end_to_end_with_candidates(tmp_path):
    root = tmp_path / "data"
    build_fixture(root, good={"eps_5103": (20.0, 6.0), "eps_5109": (21.0, 4.0), "eps_5112": (23.0, 7.0)}, seed=1)
    out = tmp_path / "out"
    sel = AV.main(["--data", str(root), "--out", str(out)])
    # eps_5112 (23.0, 7.0) is dominated by mp:headlink (22.386, 5.511)
    assert sel["candidates"] == ["eps_5103", "eps_5109"] and sel["k_v3"] == 2
    dec = _read(out, "decisions.csv")
    assert len(dec) == 2 * 2 * 3 * 4 and (dec.level == 1 - 0.05 / 2).all()
    assert (dec.car_n == 40).all()
    # one cell recomputed directly with the Phase C function
    df = pd.read_csv(out / "per_episode.csv", comment="#", dtype={"window": str})
    df["window"] = df["window"].str.zfill(4)
    r = AN.cond(df, "v3_eps_5103", AV.REPLICA, "main", "2x", 1 - 0.05 / 2)
    row = dec[(dec.candidate == "v3_eps_5103") & (dec.scenario == "main") & (dec.density == "2x")
              & (dec.comparison == "H1")].iloc[0]
    assert row.car_hi == pytest.approx(r["car_hi"]) and bool(row.dominates) == r["dominates"]
    assert "C1 / C2 / C3 (descriptive, not decision tests" in (out / "RESULTS_V3.md").read_text(encoding="utf-8")

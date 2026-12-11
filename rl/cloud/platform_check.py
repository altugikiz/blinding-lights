#!/usr/bin/env python3
"""
platform_check.py — platform-equivalence check of the real-plan study (Phase A references).

One command. It re-runs, on the current machine, exactly the Phase A commands and compares the
outputs with the references recorded on the reference Mac:

  1 golden       `python evaluation.py` (golden_check force=True) + every scalar field of the
                 golden episode vs rl/cloud/reference/golden_full.json
  2 verify       the 20 verification episodes (rl/results/real_plan_study/verify/jobs.json via
                 rp_batch.py) vs verify/batch_w4: every metric column + green-interval files
                 byte-exact; plus re-generation of the committed main demand files (byte-exact)
  3 selection    the 112-episode tuning selection set vs tuning/selection, same comparisons, and
                 whether the frozen selection (rp_tune_select rule) would be identical
  4 smoke        `rp_train.py --seed 4101 --steps 10000 --ckpt-interval 2500` (the exact Phase A
                 smoke command): train_log.csv row by row excluding wall_s, and policy-parameter
                 sha256 of ck_2500/5000/7500/10000 and final.zip
  5 timing       s/episode at 1 worker and at the best of {2,3,4}; training steps/s at 1 worker
                 (section 4) and at that worker count (k concurrent copies of the smoke command,
                 whose hashes are also checked); wall-clock projections (ESTIMATES)
  6 report       platform_check.md + platform_check.json with the overall and per-section verdicts

Verdicts: IDENTICAL (everything exact, incl. hashes), NUMERIC_DRIFT (only tiny float differences
within the tolerances below, frozen selection unchanged, golden values equal at stored precision),
DIFFERENT (otherwise). Tolerances are fixed here, before any non-Mac run.

Resumable: a section is complete iff $OUT/<section>.json exists; completed sections are skipped.
Usage:
  python rl/cloud/platform_check.py [--out DIR] [--scratch DIR] [--max-workers N]
                                    [--sumo-home DIR] [--push]
Defaults: --out $OUT or /kaggle/working/platform_check; --scratch $SCRATCH or
/kaggle/temp/pc_scratch; --max-workers $MAX_WORKERS or 4.
--push copies $OUT to rl/results/platform_check/kaggle/ on branch kaggle-runs and pushes it with
GITHUB_TOKEN through an environment-based credential helper (the token is never written, printed
or put on a command line).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RL = HERE.parent
REPO = RL.parent
STUDY_CODE = RL / "real_plan_study"
STUDY = RL / "results" / "real_plan_study"
REF = HERE / "reference"
SECTIONS = ["golden", "verify", "selection", "smoke", "timing"]

# commit identity for --push (read from the reference Mac's git config when this file was written)
DEFAULT_AUTHOR_NAME = "Altuğ İkiz"
DEFAULT_AUTHOR_EMAIL = "altugikiz10@gmail.com"
PUSH_BRANCH = "kaggle-runs"
PUSH_DIR = "rl/results/platform_check/kaggle"

# ── tolerances for NUMERIC_DRIFT (fixed before any non-Mac run) ────────────────────────────────
# Episode metrics are stored rounded (mostly 2 decimals): a float column may differ by at most one
# unit in the last stored decimal (abs <= 0.01) or rel <= 1e-6; integer columns, strings and
# green-interval files must be exact.
EP_ABS_TOL, EP_REL_TOL = 0.01, 1e-6
# Golden: the three golden-table values must be exactly the stored ones; other float fields as above.
GOLDEN_KEYS = {"n_arrived": 821, "tram_delay_mean": 20.65, "e3_mean": 8.73}
# Smoke training: integer log fields exact; float log fields rel <= 1e-4 (reward) / 1e-3 (td_loss,
# 6-decimal reward and the loss are printed at full precision, so any trajectory divergence shows);
# model parameters max |diff| <= 1e-5.
LOG_FLOAT_TOL = {"ep_reward_scaled": 1e-4, "td_loss": 1e-3, "car_e3": 1e-6, "tram_delay": 1e-6}
PARAM_ABS_TOL = 1e-5

# Phase B sizes for the projections
PHASE_B_RUNS = 32                         # Amendment 2 (2 arms eps/faithful x 16 seeds), approved,
                                          # to be committed as the first step of Phase B
PREREG_RUNS = 16                          # PREREGISTRATION.md Amendment 1 a (seeds 4101-4116)
AMENDMENT_NOTE = ("The 32-run figures depend on Amendment 2 (two arms, eps and faithful, x 16 seeds "
                  "= 32 trainings; approved, to be committed as the first step of Phase B before any "
                  "training). The 16-run figures are the committed pre-registration (Amendment 1 a). "
                  "The health-check count (32 models x 2 seeds x 3 densities + 18) also assumes "
                  "Amendment 2.")
STEPS_PER_RUN = 200_000                   # PREREGISTRATION.md §4a line 88: 200 000 timesteps
HEALTH_EPISODES = 32 * 2 * 3 + 18         # 32 models x seeds 101/102 x 1x/2x/3x + 18 baseline
KAGGLE_SESSION_H = 12.0
# timing job set (validation seeds only; mixed densities 1x/2x/3x like the health check)
TIMING_JOBS = [{"ctrl": c, "scenario": "main", "density": d, "seed": s, "window": "0809"}
               for c in ("rl_random", "mp:full") for d in ("1x", "2x", "3x") for s in (101, 102)]
SMOKE_ARGS = ["--seed", "4101", "--steps", "10000", "--ckpt-interval", "2500"]
SMOKE_STEPS = 10_000


# ── environment ────────────────────────────────────────────────────────────────────────────────
def _sumo_bin(home: Path) -> Path | None:
    for b in (home / "bin", home.parent.parent / "bin"):      # pip wheel / macOS framework
        if (b / "sumo").exists():
            return b
    return None


def setup_sumo(override: str | None) -> dict:
    """SUMO_HOME priority: --sumo-home, the venv's eclipse-sumo wheel, existing $SUMO_HOME."""
    cands = []
    if override:
        cands.append(("--sumo-home", Path(override)))
    try:
        import importlib.util
        spec = importlib.util.find_spec("sumo")
        if spec and spec.origin:
            cands.append(("venv eclipse-sumo", Path(spec.origin).parent))
    except Exception:
        pass
    if os.environ.get("SUMO_HOME"):
        cands.append(("$SUMO_HOME", Path(os.environ["SUMO_HOME"])))
    for how, home in cands:
        b = _sumo_bin(home)
        if b is not None and (home / "tools").is_dir():
            os.environ["SUMO_HOME"] = str(home)
            os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")
            v = subprocess.run([str(b / "sumo"), "--version"], capture_output=True, text=True).stdout
            first = v.splitlines()[0] if v else "unknown"
            if "1.27.1" not in first:
                sys.exit(f"SUMO at {home} reports '{first}', expected 1.27.1")
            return {"sumo_home": str(home), "how": how, "sumo_version": first,
                    "sumo_build": next((l for l in v.splitlines() if l.startswith("Build features")), "unknown")}
    sys.exit("no SUMO 1.27.1 installation found (use --sumo-home)")


def cpu_name() -> str:
    try:
        if sys.platform == "darwin":
            return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                  text=True).stdout.strip()
        for ln in open("/proc/cpuinfo"):
            if ln.startswith("model name"):
                return ln.split(":", 1)[1].strip()
    except Exception:
        pass
    return "unknown"


def env_info(sumo: dict) -> dict:
    from importlib import metadata
    pk = {}
    for n in ("torch", "numpy", "stable_baselines3", "gymnasium", "sumo-rl", "traci", "sumolib",
              "pandas", "scipy", "eclipse-sumo"):
        try:
            pk[n] = metadata.version(n)
        except Exception:
            pk[n] = "not installed"
    head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip() or "unknown"
    return {"python": platform.python_version(), "executable": sys.executable,
            "platform": platform.platform(), "machine": platform.machine(), "cpu": cpu_name(),
            "logical_cpus": os.cpu_count(), "packages": pk, "git_head": head, **sumo}


# ── helpers ────────────────────────────────────────────────────────────────────────────────────
def run_logged(cmd, log: Path, cwd: Path, env=None) -> tuple[int, float]:
    t0 = time.time()
    with open(log, "a") as f:
        f.write(f"\n$ {' '.join(map(str, cmd))}\n"); f.flush()
        rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=str(cwd), env=env).returncode
    return rc, time.time() - t0


def batch(jobs_file: Path, out_dir: Path, workers: int, log: Path) -> tuple[int, float, bool]:
    """rp_batch.py (unchanged Phase A runner). Returns rc, wall seconds, resumed flag."""
    resumed = out_dir.exists() and any(out_dir.glob("*.done"))
    env = dict(os.environ, MAX_WORKERS=str(workers))
    rc, dt = run_logged([sys.executable, str(STUDY_CODE / "rp_batch.py"), "--jobs", str(jobs_file),
                         "--out-dir", str(out_dir)], log, STUDY_CODE, env)
    return rc, dt, resumed


def _num(s):
    try:
        if re.fullmatch(r"[+-]?\d+", s.strip()):
            return int(s)
        return float(s)
    except (ValueError, AttributeError):
        return None


def compare_episodes(new_dir: Path, ref_dir: Path, tags: list[str]) -> dict:
    """Every metric column of every episode + byte-exact green-interval files."""
    cols, missing, greens_eq, greens_diff, files_eq = {}, [], 0, [], 0
    for t in tags:
        rn, rr = new_dir / f"{t}.csv", ref_dir / f"{t}.csv"
        if not (new_dir / f"{t}.done").exists() or not rn.exists():
            missing.append(t); continue
        files_eq += rn.read_bytes() == rr.read_bytes()
        a, b = next(csv.DictReader(open(rn))), next(csv.DictReader(open(rr)))
        for k in sorted(set(a) | set(b)):
            c = cols.setdefault(k, {"n": 0, "exact": 0, "max_abs": 0.0, "max_rel": 0.0,
                                    "kind": "int", "nonnumeric_mismatch": 0})
            va, vb = a.get(k), b.get(k)
            c["n"] += 1
            if va == vb:
                c["exact"] += 1
            na, nb = _num(va) if va is not None else None, _num(vb) if vb is not None else None
            if na is None or nb is None:
                c["kind"] = "str"
                if va != vb:
                    c["nonnumeric_mismatch"] += 1
                continue
            if isinstance(na, float) or isinstance(nb, float):
                if c["kind"] == "int":
                    c["kind"] = "float"
            d = abs(na - nb)
            c["max_abs"] = max(c["max_abs"], d)
            if d:
                c["max_rel"] = max(c["max_rel"], d / max(abs(na), abs(nb)))
        gn, gr = new_dir / f"{t}_greens.csv", ref_dir / f"{t}_greens.csv"
        if gn.exists() and gn.read_bytes() == gr.read_bytes():
            greens_eq += 1
        else:
            greens_diff.append(t)
    n = len(tags) - len(missing)
    mism = {k: v for k, v in cols.items() if v["exact"] != v["n"]}
    # int-kind columns that differ, non-numeric mismatches, or float diffs beyond tolerance
    hard = [k for k, v in mism.items() if v["kind"] != "float" or v["nonnumeric_mismatch"]]
    soft_over = [k for k, v in mism.items() if v["kind"] == "float" and not v["nonnumeric_mismatch"]
                 and v["max_abs"] > EP_ABS_TOL and v["max_rel"] > EP_REL_TOL]
    if not missing and not mism and greens_eq == len(tags) and files_eq == len(tags):
        verdict = "IDENTICAL"
    elif not missing and not hard and not soft_over and greens_eq == len(tags):
        verdict = "NUMERIC_DRIFT"
    else:
        verdict = "DIFFERENT"
    return {"verdict": verdict, "episodes": len(tags), "compared": n, "missing": missing,
            "metric_files_byte_identical": files_eq, "greens_files_identical": greens_eq,
            "greens_files_different": greens_diff, "columns": len(cols),
            "columns_all_exact": len(cols) - len(mism),
            "mismatching_columns": mism, "hard_mismatch_columns": hard,
            "float_columns_over_tolerance": soft_over}


def tags_of(jobs) -> list[str]:
    sys.path.insert(0, str(STUDY_CODE))
    from rp_run import tag_of
    return [tag_of(j["ctrl"], j["scenario"], j["density"], j["seed"], j["window"]) for j in jobs]


def worst(vs) -> str:
    order = ["IDENTICAL", "NUMERIC_DRIFT", "DIFFERENT"]
    return max(vs, key=order.index)


# ── sections ───────────────────────────────────────────────────────────────────────────────────
def sec_golden(ctx) -> dict:
    log = ctx["logs"] / "golden.log"
    rc, dt = run_logged([sys.executable, "evaluation.py"], log, RL)
    txt = log.read_text()
    tail = txt[txt.rfind("── GOLDEN"):] if "── GOLDEN" in txt else ""
    passed = rc == 0 and "GOLDEN: PASS" in tail
    gj = ctx["scratch"] / "golden_full.json"
    rc2, _ = run_logged([sys.executable, str(HERE / "make_reference.py"), "--golden-out", str(gj)], log, RL)
    ref = json.load(open(REF / "golden_full.json"))
    new = json.load(open(gj)) if rc2 == 0 and gj.exists() else {}
    diffs = {k: {"ref": ref.get(k), "new": new.get(k)} for k in sorted(set(ref) | set(new))
             if ref.get(k) != new.get(k)}
    stored_eq = all(new.get(k) == v for k, v in GOLDEN_KEYS.items())
    soft = all(isinstance(d["ref"], float) and isinstance(d["new"], (int, float))
               and abs(d["ref"] - d["new"]) <= EP_ABS_TOL for d in diffs.values())
    if passed and new and not diffs:
        verdict = "IDENTICAL"
    elif passed and new and stored_eq and soft:
        verdict = "NUMERIC_DRIFT"
    else:
        verdict = "DIFFERENT"
    return {"verdict": verdict, "golden_check_rc": rc, "golden_pass": passed,
            "golden_table": [l for l in tail.splitlines() if l.strip()],
            "golden_values_equal_at_stored_precision": stored_eq,
            "fields": len(ref), "fields_exact": len(ref) - len(diffs), "field_diffs": diffs,
            "seconds": round(dt, 1)}


def demand_regen(ctx) -> dict:
    """Re-generate every committed main demand file into scratch and compare byte-exact."""
    out = ctx["scratch"] / "demand_regen"
    shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    files = sorted(p for p in (STUDY / "demand").glob("gen_*.rou.xml") if "noUturn" not in p.name)
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; import rp_demand\n"
            "for a in sys.argv[3:]:\n"
            "    lv, sd = a.split(':'); rp_demand.main_file(float(lv), int(sd), out_dir=Path(sys.argv[2]))\n")
    args = [f"{p.name.split('_')[1]}:{p.name.split('_')[2].split('.')[0]}" for p in files]
    rc, dt = run_logged([sys.executable, "-c", code, str(STUDY_CODE), str(out)] + args,
                        ctx["logs"] / "verify.log", RL)
    same = [p.name for p in files if (out / p.name).exists() and (out / p.name).read_bytes() == p.read_bytes()]
    return {"rc": rc, "files": len(files), "byte_identical": len(same),
            "different": [p.name for p in files if p.name not in same], "seconds": round(dt, 1)}


def sec_verify(ctx) -> dict:
    jf = STUDY / "verify" / "jobs.json"
    jobs = json.load(open(jf))
    out = ctx["scratch"] / "verify"
    rc, dt, resumed = batch(jf, out, ctx["workers"], ctx["logs"] / "verify.log")
    r = compare_episodes(out, STUDY / "verify" / "batch_w4", tags_of(jobs))
    dm = demand_regen(ctx)
    r["demand_regen"] = dm
    if dm["byte_identical"] != dm["files"]:
        r["verdict"] = "DIFFERENT"
    r.update(batch_rc=rc, workers=ctx["workers"], seconds=round(dt, 1), resumed=resumed,
             s_per_episode_throughput=None if resumed else round(dt / len(jobs), 2))
    return r


def sec_selection(ctx) -> dict:
    jf = STUDY / "tuning" / "jobs_selection.json"
    jobs = json.load(open(jf))
    out = ctx["scratch"] / "selection"
    rc, dt, resumed = batch(jf, out, ctx["workers"], ctx["logs"] / "selection.log")
    tags = tags_of(jobs)
    r = compare_episodes(out, STUDY / "tuning" / "selection", tags)
    # frozen selection with the unchanged rule of rp_tune_select.py
    sys.path.insert(0, str(STUDY_CODE))
    import rp_tune_select as TS
    rows = [next(csv.DictReader(open(out / f"{t}.csv"))) for t in tags if (out / f"{t}.done").exists()]
    frozen = (STUDY / "frozen_baselines.yaml").read_text()
    sel_info = {"complete": len(rows) == 112}
    if len(rows) == 112:
        sel = {c: TS.agg(rows, c, TS.DENS_SEL) for c in TS.REPLICA + TS.MP}
        pr, wr = TS.select(TS.REPLICA, sel)
        pm, wm = TS.select(TS.MP, sel)
        exp = {"replica_spec": f'spec: "{pr}"', "mp_spec": f'spec: "{pm}"',
               "replica_car": f"validation_mean_car_delay_s: {sel[pr]['car']:.3f}",
               "replica_tram": f"validation_mean_tram_delay_s: {sel[pr]['tram']:.3f}",
               "replica_grid": f"validation_gridlocks: {sel[pr]['grid']}",
               "mp_car": f"validation_mean_car_delay_s: {sel[pm]['car']:.3f}",
               "mp_tram": f"validation_mean_tram_delay_s: {sel[pm]['tram']:.3f}",
               "mp_grid": f"validation_gridlocks: {sel[pm]['grid']}"}
        rep, mp = frozen.split("mp_ptsp_adapted:")
        found = {k: (v in (rep if k.startswith("replica") else mp)) for k, v in exp.items()}
        sel_info.update(selected_replica=pr, rule_replica=wr, selected_mp=pm, rule_mp=wm,
                        picks_identical=found["replica_spec"] and found["mp_spec"],
                        yaml_values_identical=all(found.values()), yaml_checks=found)
    r["frozen_selection"] = sel_info
    if not sel_info.get("picks_identical"):
        r["verdict"] = "DIFFERENT"
    elif not sel_info.get("yaml_values_identical") and r["verdict"] == "IDENTICAL":
        r["verdict"] = "NUMERIC_DRIFT"
    r.update(batch_rc=rc, workers=ctx["workers"], seconds=round(dt, 1), resumed=resumed,
             s_per_episode_throughput=None if resumed else round(dt / len(jobs), 2))
    return r


def train_cmd(out_dir: Path):
    return [sys.executable, str(STUDY_CODE / "rp_train.py")] + SMOKE_ARGS + ["--out-dir", str(out_dir)]


def steps_per_s(log: Path) -> float | None:
    m = re.findall(r"DONE seed=\d+ steps=\d+ in ([\d.]+)s \(([\d.]+) steps/s\)", log.read_text())
    return float(m[-1][1]) if m else None


def compare_smoke(run: Path) -> dict:
    sys.path.insert(0, str(HERE))
    import numpy as np
    import make_reference as MR
    ref = json.load(open(REF / "smoke_reference.json"))["policy_params_sha256"]
    refp = np.load(REF / "smoke_params.npz")
    hashes, max_diff = {}, {}
    for f, h in ref.items():
        if not (run / f).exists():
            hashes[f] = {"ref": h, "new": None, "equal": False}; continue
        nh = MR.params_sha256(run / f)
        hashes[f] = {"ref": h, "new": nh, "equal": nh == h}
        arr = MR.params_arrays(run / f)
        d = 0.0
        for k, v in arr.items():
            rv = refp[f"{f}::{k}"]
            d = max(d, float(np.max(np.abs(v.astype(np.float64) - rv.astype(np.float64))))) if v.shape == rv.shape else math.inf
        max_diff[f] = d
    a = list(csv.DictReader(open(REF / "train_log.csv")))
    b = list(csv.DictReader(open(run / "train_log.csv"))) if (run / "train_log.csv").exists() else []
    rows_exact, first_diff, hard, soft_over, max_rel = 0, None, 0, 0, {}
    for i, (ra, rb) in enumerate(zip(a, b)):
        ra = {k: v for k, v in ra.items() if k != "wall_s"}
        rb = {k: v for k, v in rb.items() if k != "wall_s"}
        if ra == rb:
            rows_exact += 1; continue
        if first_diff is None:
            first_diff = {"row": i + 1, "fields": {k: [ra.get(k), rb.get(k)] for k in ra if ra.get(k) != rb.get(k)}}
        for k in ra:
            if ra[k] == rb.get(k):
                continue
            if k in LOG_FLOAT_TOL and _num(ra[k]) is not None and _num(rb.get(k) or "") is not None:
                x, y = float(ra[k]), float(rb[k])
                rel = abs(x - y) / max(abs(x), abs(y), 1e-12)
                max_rel[k] = max(max_rel.get(k, 0.0), rel)
                soft_over += rel > LOG_FLOAT_TOL[k]
            else:
                hard += 1
    same_len = len(a) == len(b)
    all_hash = all(v["equal"] for v in hashes.values())
    if same_len and rows_exact == len(a) and all_hash:
        verdict = "IDENTICAL"
    elif same_len and hard == 0 and soft_over == 0 and all(v <= PARAM_ABS_TOL for v in max_diff.values()):
        verdict = "NUMERIC_DRIFT"
    else:
        verdict = "DIFFERENT"
    return {"verdict": verdict, "log_rows_ref": len(a), "log_rows_new": len(b),
            "log_rows_exact_excl_wall": rows_exact, "first_differing_row": first_diff,
            "log_float_max_rel": max_rel, "hashes": hashes, "params_max_abs_diff": max_diff}


def sec_smoke(ctx) -> dict:
    run = ctx["scratch"] / "smoke" / "run_A"
    shutil.rmtree(run, ignore_errors=True)            # always a fresh, uninterrupted run (timing)
    log = ctx["logs"] / "smoke.log"
    rc, dt = run_logged(train_cmd(run), log, STUDY_CODE)
    r = compare_smoke(run)
    r.update(train_rc=rc, seconds=round(dt, 1), steps_per_s=steps_per_s(log))
    return r


def sec_timing(ctx) -> dict:
    tdir = ctx["scratch"] / "timing"
    shutil.rmtree(tdir, ignore_errors=True); tdir.mkdir(parents=True)
    jf = tdir / "jobs_timing.json"
    json.dump(TIMING_JOBS, open(jf, "w"), indent=1)
    log = ctx["logs"] / "timing.log"
    n = len(TIMING_JOBS)
    cands = [1] + [k for k in (2, 3, 4) if k <= ctx["workers"]]
    ev = {}
    for k in cands:
        rc, dt, _ = batch(jf, tdir / f"eval_w{k}", k, log)
        ev[k] = {"rc": rc, "wall_s": round(dt, 1), "s_per_episode": round(dt / n, 2)}
    best = min((k for k in cands if k > 1), key=lambda k: ev[k]["s_per_episode"], default=1)
    smoke = json.load(open(ctx["out"] / "smoke.json"))
    sps1 = smoke.get("steps_per_s")
    tr = {"1": {"steps_per_s_per_run": sps1, "source": "section 4 (smoke run)"}}
    conc = {}
    if best > 1:
        procs = []
        t0 = time.time()
        for i in range(best):
            d = tdir / f"train_k{best}" / f"copy{i + 1}"
            lg = open(tdir / f"train_k{best}_copy{i + 1}.log", "w")
            procs.append((subprocess.Popen(train_cmd(d), stdout=lg, stderr=subprocess.STDOUT,
                                           cwd=str(STUDY_CODE)), d, lg))
        for p, d, lg in procs:
            p.wait(); lg.close()
        wall = time.time() - t0
        sps = [steps_per_s(tdir / f"train_k{best}_copy{i + 1}.log") for i in range(best)]
        for i, (p, d, lg) in enumerate(procs):
            c = compare_smoke(d)
            conc[f"copy{i + 1}"] = {"rc": p.returncode, "verdict": c["verdict"],
                                    "hashes_equal": all(v["equal"] for v in c["hashes"].values())}
            with open(log, "a") as f:
                f.write((tdir / f"train_k{best}_copy{i + 1}.log").read_text())
        ok = [s for s in sps if s]
        tr[str(best)] = {"steps_per_s_per_run": round(sum(ok) / len(ok), 1) if ok else None,
                         "per_copy": sps, "aggregate_steps_per_s": round(sum(ok), 1) if ok else None,
                         "wall_s": round(wall, 1)}
    # projections (ESTIMATES: smoke throughput is early-training, untrained-policy throughput)
    sps_b = tr[str(best)]["steps_per_s_per_run"] or sps1
    proj = {}
    if sps_b:
        run_h = STEPS_PER_RUN / sps_b / 3600
        for runs in (PHASE_B_RUNS, PREREG_RUNS):
            for sessions in (1, 3):
                waves = math.ceil(runs / (best * sessions))
                wall_h = waves * run_h
                proj[f"training_{runs}runs_{sessions}_session"] = {
                    "runs": runs, "steps_per_run": STEPS_PER_RUN, "parallel_per_session": best,
                    "hours_per_run": round(run_h, 2), "waves": waves, "wall_h": round(wall_h, 1),
                    "12h_sessions_needed_per_lane": math.ceil(wall_h / KAGGLE_SESSION_H)}
    if sps1:
        for runs in (PHASE_B_RUNS, PREREG_RUNS):
            proj[f"training_{runs}runs_1_session_1_worker"] = {
                "wall_h": round(runs * STEPS_PER_RUN / sps1 / 3600, 1)}
    spe = ev[best]["s_per_episode"]
    for sessions in (1, 3):
        h = HEALTH_EPISODES * spe / sessions / 3600
        proj[f"health_check_{sessions}_session"] = {"episodes": HEALTH_EPISODES, "workers": best,
                                                    "s_per_episode": spe, "wall_h": round(h, 2)}
    verdict = "IDENTICAL" if all(v["hashes_equal"] for v in conc.values()) else \
        worst([v["verdict"] for v in conc.values()])
    return {"verdict": verdict, "eval": {str(k): v for k, v in ev.items()}, "best_workers": best,
            "timing_jobs": n, "train": tr, "concurrent_copies": conc, "projections": proj,
            "note": "projections are estimates: training throughput from the 10 000-step smoke run "
                    "(early, untrained policy); evaluation from 12 rl_random/mp:full episodes at 1x/2x/3x"}


# ── report ─────────────────────────────────────────────────────────────────────────────────────
def overall(res: dict) -> str:
    vs = [res[s]["verdict"] for s in SECTIONS if s in res]
    if len(vs) < len(SECTIONS):
        return "INCOMPLETE"
    if all(v == "IDENTICAL" for v in vs):
        return "IDENTICAL"
    if "DIFFERENT" in vs or not res["selection"]["frozen_selection"].get("picks_identical") \
            or not res["golden"]["golden_values_equal_at_stored_precision"]:
        return "DIFFERENT"
    return "NUMERIC_DRIFT"


def write_report(ctx, res: dict):
    v = overall(res)
    env = res["env"]
    j = {"verdict": v, "sections": {s: res[s]["verdict"] for s in SECTIONS if s in res},
         "env": env, "results": {s: res[s] for s in SECTIONS if s in res},
         "tolerances": {"episode_abs": EP_ABS_TOL, "episode_rel": EP_REL_TOL,
                        "log_float_rel": LOG_FLOAT_TOL, "param_abs": PARAM_ABS_TOL}}
    json.dump(j, open(ctx["out"] / "platform_check.json", "w"), indent=1, default=str)
    L = [f"# Platform check — verdict: **{v}**", "",
         f"Machine: {env['cpu']}, {env['logical_cpus']} logical CPUs, {env['platform']}; Python "
         f"{env['python']}; {env['sumo_version']} ({env['how']}); torch {env['packages']['torch']}, "
         f"numpy {env['packages']['numpy']}, SB3 {env['packages']['stable_baselines3']}. Repo HEAD "
         f"`{env['git_head'][:7]}`. Workers {ctx['workers']}.", "",
         "| section | verdict | key facts |", "|---|---|---|"]
    g = res.get("golden")
    if g:
        L.append(f"| 1 golden | {g['verdict']} | golden {'PASS' if g['golden_pass'] else 'FAIL'}; "
                 f"{g['fields_exact']}/{g['fields']} fields exact |")
    for s, name in (("verify", "2 verification (20)"), ("selection", "3 tuning selection (112)")):
        r = res.get(s)
        if r:
            extra = ""
            if s == "verify":
                extra = f"; demand regen {r['demand_regen']['byte_identical']}/{r['demand_regen']['files']} byte-exact"
            if s == "selection":
                fs = r["frozen_selection"]
                extra = (f"; frozen selection {'identical' if fs.get('picks_identical') else 'CHANGED'} "
                         f"({fs.get('selected_replica')}, {fs.get('selected_mp')}), yaml values "
                         f"{'identical' if fs.get('yaml_values_identical') else 'differ'}")
            L.append(f"| {name} | {r['verdict']} | {r['compared']}/{r['episodes']} episodes; metric files "
                     f"byte-identical {r['metric_files_byte_identical']}; columns exact "
                     f"{r['columns_all_exact']}/{r['columns']}; greens identical "
                     f"{r['greens_files_identical']}/{r['episodes']}; {r['seconds']} s{extra} |")
    sm = res.get("smoke")
    if sm:
        L.append(f"| 4 smoke training | {sm['verdict']} | log rows exact {sm['log_rows_exact_excl_wall']}/"
                 f"{sm['log_rows_ref']} (new {sm['log_rows_new']}); hashes equal "
                 f"{sum(h['equal'] for h in sm['hashes'].values())}/{len(sm['hashes'])}; "
                 f"{sm['seconds']} s, {sm['steps_per_s']} steps/s |")
    t = res.get("timing")
    if t:
        cc = t["concurrent_copies"]
        L.append(f"| 5 timing | {t['verdict']} | best workers {t['best_workers']}; concurrent smoke copies "
                 f"hash-equal {sum(c['hashes_equal'] for c in cc.values())}/{len(cc)} |")
        L += ["", "## Timing (measured)", "",
              "| workers | s per evaluation episode (throughput) |", "|---|---|"]
        L += [f"| {k} | {e['s_per_episode']} |" for k, e in t["eval"].items()]
        L += ["", "| workers | training steps/s per run | aggregate |", "|---|---|---|"]
        L += [f"| {k} | {e['steps_per_s_per_run']} | {e.get('aggregate_steps_per_s', e['steps_per_s_per_run'])} |"
              for k, e in t["train"].items()]
        L += ["", "## Projections (ESTIMATES)", ""]
        for k, p in t["projections"].items():
            L.append(f"- {k}: " + ", ".join(f"{a}={b}" for a, b in p.items()))
        L += ["", t["note"] + ".", "", AMENDMENT_NOTE]
    L += ["", "## Details", "",
          "Per-section JSON files hold every comparison (mismatching columns with exact counts, max "
          "absolute and relative differences, differing green files, log rows, hashes, max parameter "
          "difference). `episodes.tar.gz` holds the re-run episode CSVs, green files and train logs; "
          "`logs.tar.gz` the console logs.", "",
          "Tolerances (fixed before any non-Mac run): episode float columns abs <= "
          f"{EP_ABS_TOL} or rel <= {EP_REL_TOL}; integer columns, strings and green files exact; "
          f"smoke log float rel {LOG_FLOAT_TOL}, other log fields exact; parameters abs <= {PARAM_ABS_TOL}."]
    (ctx["out"] / "platform_check.md").write_text("\n".join(L) + "\n")
    return v


def pack(ctx):
    sc = ctx["scratch"]
    with tarfile.open(ctx["out"] / "episodes.tar.gz", "w:gz") as tf:
        for sub in ("verify", "selection"):
            d = sc / sub
            if d.exists():
                for p in sorted(d.glob("*.csv")):
                    tf.add(p, arcname=f"{sub}/{p.name}")
        for p in [sc / "smoke" / "run_A" / "train_log.csv"] + sorted((sc / "timing").glob("train_k*/copy*/train_log.csv")):
            if p.exists():
                tf.add(p, arcname=str(p.relative_to(sc)))
        if (sc / "golden_full.json").exists():
            tf.add(sc / "golden_full.json", arcname="golden_full.json")
    with tarfile.open(ctx["out"] / "logs.tar.gz", "w:gz") as tf:
        for p in sorted(ctx["logs"].glob("*.log")):
            tf.add(p, arcname=p.name)


# ── push ───────────────────────────────────────────────────────────────────────────────────────
def push(ctx, verdict: str):
    if not os.environ.get("GITHUB_TOKEN"):
        sys.exit("--push needs GITHUB_TOKEN in the environment")
    # credential helper reads the token from the environment at run time; nothing is stored
    helper = '!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f'
    g = ["git", "-c", "credential.helper=", "-c", f"credential.helper={helper}"]
    name = os.environ.get("GIT_AUTHOR_NAME", DEFAULT_AUTHOR_NAME)
    mail = os.environ.get("GIT_AUTHOR_EMAIL", DEFAULT_AUTHOR_EMAIL)
    genv = dict(os.environ, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=mail,
                GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=mail, GIT_TERMINAL_PROMPT="0")

    def git(*a, cwd=REPO, check=True):
        r = subprocess.run(g + list(a), cwd=str(cwd), env=genv, capture_output=True, text=True)
        if check and r.returncode != 0:
            sys.exit(f"git {a[0]} failed (rc {r.returncode}): {r.stderr.strip()[-400:]}")
        return r

    exists = bool(git("ls-remote", "--heads", "origin", PUSH_BRANCH).stdout.strip())
    wt = ctx["scratch"] / "push_worktree"
    git("worktree", "remove", "--force", str(wt), check=False)
    shutil.rmtree(wt, ignore_errors=True)
    git("worktree", "prune")
    for attempt in range(3):
        if exists:
            git("fetch", "-q", "origin", f"{PUSH_BRANCH}:refs/remotes/origin/{PUSH_BRANCH}")
            git("worktree", "add", "-q", "-B", PUSH_BRANCH, str(wt), f"origin/{PUSH_BRANCH}")
        else:
            git("worktree", "add", "-q", "-B", PUSH_BRANCH, str(wt), "HEAD")
        dst = wt / PUSH_DIR
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(ctx["out"], dst)
        git("add", "-f", PUSH_DIR, cwd=wt)
        if git("diff", "--cached", "--quiet", cwd=wt, check=False).returncode != 0:
            git("commit", "-q", "-m", f"platform check on Kaggle: {verdict}", cwd=wt)
        r = git("push", "-q", "origin", f"{PUSH_BRANCH}:{PUSH_BRANCH}", cwd=wt, check=False)
        head = git("rev-parse", "HEAD", cwd=wt).stdout.strip()
        git("worktree", "remove", "--force", str(wt), check=False)
        if r.returncode == 0:
            print(f"pushed {PUSH_DIR} to {PUSH_BRANCH} @ {head[:7]}", flush=True)
            return
        exists = True                     # rejected (e.g. branch created meanwhile): rebuild on it
        time.sleep(5)
    sys.exit("push failed 3 times")


# ── main ───────────────────────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--out", default=os.environ.get("OUT", "/kaggle/working/platform_check"))
    ap.add_argument("--scratch", default=os.environ.get("SCRATCH", "/kaggle/temp/pc_scratch"))
    ap.add_argument("--max-workers", type=int, default=int(os.environ.get("MAX_WORKERS", "4")))
    ap.add_argument("--sumo-home", default=None, help="SUMO_HOME override (non-Kaggle runs)")
    ap.add_argument("--push", action="store_true")
    a = ap.parse_args()
    if not 1 <= a.max_workers <= 4:
        sys.exit("--max-workers must be 1..4 (rp_batch.py limit)")
    sumo = setup_sumo(a.sumo_home)
    out, scratch = Path(a.out).resolve(), Path(a.scratch).resolve()
    out.mkdir(parents=True, exist_ok=True); scratch.mkdir(parents=True, exist_ok=True)
    (scratch / "tmp").mkdir(exist_ok=True)
    os.environ["TMPDIR"] = str(scratch / "tmp")          # tripinfo / training demand temp files
    os.environ["MAX_WORKERS"] = str(a.max_workers)
    ctx = {"out": out, "scratch": scratch, "workers": a.max_workers, "logs": scratch / "logs"}
    ctx["logs"].mkdir(exist_ok=True)
    envj = out / "env.json"
    env = env_info(sumo)
    if not envj.exists():
        json.dump(env, open(envj, "w"), indent=1)
    res = {"env": json.load(open(envj))}
    funcs = {"golden": sec_golden, "verify": sec_verify, "selection": sec_selection,
             "smoke": sec_smoke, "timing": sec_timing}
    for s in SECTIONS:
        f = out / f"{s}.json"
        if f.exists():
            res[s] = json.load(open(f))
            print(f"[{s}] already complete: {res[s]['verdict']}", flush=True)
            continue
        print(f"[{s}] running ...", flush=True)
        t0 = time.time()
        r = funcs[s](ctx)
        r["section_wall_s"] = round(time.time() - t0, 1)
        json.dump(r, open(f.with_suffix(".tmp"), "w"), indent=1, default=str)
        os.replace(f.with_suffix(".tmp"), f)            # completion marker = the section JSON
        res[s] = r
        print(f"[{s}] {r['verdict']} ({r['section_wall_s']} s)", flush=True)
    pack(ctx)
    v = write_report(ctx, res)
    nfiles = sum(1 for _ in out.iterdir())
    print(f"VERDICT {v}  sections " + " ".join(f"{s}={res[s]['verdict']}" for s in SECTIONS)
          + f"  ({nfiles} files in {out})", flush=True)
    if a.push:
        push(ctx, v)


if __name__ == "__main__":
    main()

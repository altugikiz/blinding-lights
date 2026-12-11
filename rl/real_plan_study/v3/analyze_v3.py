"""
analyze_v3.py — analysis of the v3 exploratory follow-up, exactly the reporting of
rl/results/real_plan_study/v3_exploratory/V3_PLAN.md §5.5 (PREREGISTRATION Amendment 5).
EXPLORATORY (Amendment 5), not confirmatory. Nothing here can overturn, qualify or re-open the
Phase C verdict. Nothing is simulated here; missing data is reported as missing, never filled.

Committed before any v3eval output is imported or read (V3_PLAN.md §5.7 step 6).

The Phase C statistics and eligibility rule are REUSED, not re-implemented:
  * analyze_phase_c: cp (Clopper-Pearson), paired (paired t CI by (seed, window)), cond (C1/C2/C3
    with C1_MARGIN = 0.5), level_for (Bonferroni 1 - 0.05/k), seed_robustness, summary, safety,
    gridlock_table, load, _loses_to_mp, dec_table;
  * pc_select: validation_summary, select_arm (eligibility + Pareto + k <= 3), ALT_THRESHOLD;
  * phase_c_kaggle: frozen_baseline_means and the select-stage tolerance (|delta| > 5e-4 fails);
  * v3_episode: check_seed (Phase C evaluation seeds 10001-10020 always refused).

Input  (--data): a directory laid out like kaggle-runs rl/results/real_plan_study/v3_exploratory/:
         units/<unit>/{episodes.csv, greens.csv.gz, [forced_greens.csv.gz], MANIFEST.json}
         train/<run>/{collapse.csv, MANIFEST.json}, eval/MODELS.json
       (--jobs) the frozen jobs_v3.json, (--plan) V3_PLAN.md (its recorded sha256 is checked).
Output (--out, default rl/results/real_plan_study/v3_exploratory/): RESULTS_V3.md and the CSVs
         listed in OUTPUT_FILES. Every CSV starts with the comment line
         "# EXPLORATORY (Amendment 5), not confirmatory" (read with pandas comment="#").

Guards, all before anything is computed (InputError, nothing written):
  1. sha256 of --jobs == the sha256 recorded in --plan == v3_episode.FROZEN_JOBS_V3_SHA256;
  2. no Phase C evaluation seed (10001-10020) in the job list or in any data row; every seed passes
     v3_episode.check_seed (non-dry-run);
  3. completeness: every v3eval unit of jobs_v3.json present exactly once (one directory, one
     MANIFEST naming it), no extra units, MANIFEST complete / not dry run / jobs sha256 / file
     sha256s / n_episodes, episode rows = exactly the planned (density, seed, window) set
     (8 validation, 40 evaluation), forced_greens.csv.gz present for v3 units; training
     collapse.csv sha256s and eval/MODELS.json hashes consistent;
  4. the validation baselines equal frozen_baselines.yaml (as the Phase C select stage, V3_PLAN §5.4).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
REPO = STUDY.parents[1]
for p in (str(HERE), str(STUDY), str(STUDY / "phase_c"), str(STUDY.parent), str(REPO / "rl" / "cloud")):
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np                           # noqa: E402
import pandas as pd                          # noqa: E402

import analyze_phase_c as AN                 # noqa: E402  (Phase C statistics, reused unchanged)
import pc_select as SEL                      # noqa: E402  (Phase C eligibility rule, reused unchanged)
import v3_episode as V                       # noqa: E402  (frozen sha256, seed guard)

V3_DIR = REPO / "rl" / "results" / "real_plan_study" / "v3_exploratory"
JOBS = V3_DIR / "jobs_v3.json"
PLAN = V3_DIR / "V3_PLAN.md"
PHASE_C_SELECTION = REPO / "rl" / "results" / "real_plan_study" / "phase_c" / "select" / "SELECTION.json"
LABEL = "EXPLORATORY (Amendment 5), not confirmatory"
REPLICA, MP, FIXED = AN.REPLICA, AN.MP, AN.FIXED
BASELINE_LABELS = [FIXED, MP, REPLICA]
VAL_BASELINES = {"val__replica-3-20": "replica:3:20", "val__mp-headlink": "mp:headlink"}
CELLS = [(sc, d) for sc in AN.SCENS for d in AN.ALL_DENS]
V2_DENS = AN.ALL_DENS                        # v3 vs v2: main scenario only (Amendment 5.4)
FX_ENDS = ["gap", "max", "tram_force", "other", "episode_end"]
SIGNAL_VIOL = ["viol_conflict", "viol_g_to_r", "viol_r_to_y", "min_green_viol", "max_green_viol"]
TRAM_DURING_FX_NOTE = ("NOT RECORDED in the v3 logs: the v3 unit outputs hold per-episode tram means "
                       "(tram_delay, tram_n) and per-forced-green records (phase, start, actuated_s, end, "
                       "extensions), but no per-tram timing, so the tram delay accrued while a forced green "
                       "was active (affected trams, seconds) cannot be computed. Not estimated. The closest "
                       "recorded quantity is the number of forced greens ended by the 60 s tram force "
                       "(fx_end_tram_force), reported above.")
OUTPUT_FILES = ["RESULTS_V3.md", "units_status.csv", "per_episode.csv", "selection.csv", "decisions.csv",
                "seed_robustness.csv", "summary.csv", "v3_vs_baselines.csv", "safety.csv",
                "gridlock_by_density.csv", "v3_vs_v2_models.csv", "v3_vs_v2_pooled.csv",
                "forced_green_cells.csv", "forced_green_lengths.csv"]
MAXRED_CAVEAT_V3 = (AN.MAXRED_CAVEAT + ". It is stronger in v3: the RL mask borrows the replica's extension "
                    "rule for forced greens, so v3 is partly a hybrid of the agent and the replica's "
                    "actuation, and a v3-vs-replica difference reflects both (Amendment 5.5)")


class InputError(RuntimeError):
    """Any guard failure: the analysis aborts before computing anything."""


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ── guards ──────────────────────────────────────────────────────────────────────────────────────
def check_jobs_sha(jobs_path: Path, plan_path: Path) -> dict:
    """Guard 1: jobs sha256 == the one recorded in V3_PLAN.md == the frozen constant."""
    found = set(re.findall(r"sha256 `([0-9a-f]{64})`", Path(plan_path).read_text(encoding="utf-8")))
    if len(found) != 1:
        raise InputError(f"{plan_path}: expected exactly one recorded jobs sha256, found {sorted(found)}")
    rec = found.pop()
    h = sha256(jobs_path)
    if h != rec:
        raise InputError(f"jobs file {jobs_path} sha256 {h} != sha256 recorded in {plan_path.name} {rec}")
    if rec != V.FROZEN_JOBS_V3_SHA256:
        raise InputError(f"sha256 recorded in {plan_path.name} {rec} != v3_episode.FROZEN_JOBS_V3_SHA256 "
                         f"{V.FROZEN_JOBS_V3_SHA256}")
    return json.load(open(jobs_path, encoding="utf-8"))


def check_seeds(data: Path, jobs: dict, jobs_path: Path) -> None:
    """Guard 2: refuse Phase C evaluation seeds anywhere (job list or data), then v3_episode.check_seed."""
    ev = jobs["eval"]
    listed = set(ev["eval_seeds"]) | set(ev["validation"]["seeds"])
    bad = sorted(listed & V.PHASE_C_EVAL_SEEDS)
    if bad:
        raise InputError(f"job list contains Phase C evaluation seeds {bad}; v3 never uses 10001-10020")
    if ev["eval_seeds"] != V.V3_EVAL_SEEDS:
        raise InputError(f"job list eval seeds {ev['eval_seeds']} != Amendment 5.4 {V.V3_EVAL_SEEDS}")
    seen = set()
    for f in sorted((data / "units").glob("*/episodes.csv")):
        s = pd.read_csv(f, usecols=["seed"])["seed"].astype(int)
        hit = sorted(set(s) & V.PHASE_C_EVAL_SEEDS)
        if hit:
            raise InputError(f"{f.parent.name}: Phase C evaluation seeds {hit} in the data; refusing to run "
                             f"(v3 never uses 10001-10020)")
        seen |= set(s)
    for s in sorted(seen):
        try:
            V.check_seed(s, False, jobs_path)
        except V.SeedError as e:
            raise InputError(f"seed guard: {e}") from e


def _expected_keys(u: dict, ev: dict) -> list[tuple]:
    if u["block"] == "validation":
        v = ev["validation"]
        return sorted((d, s, w) for d in v["densities"] for s in v["seeds"] for w in v["windows"])
    return sorted((u["density"], s, w) for s in ev["eval_seeds"] for w in ev["windows"])


def check_completeness(data: Path, jobs: dict) -> None:
    """Guard 3: every unit exactly once, no extras, planned episode set, manifests and hashes."""
    ev, problems = jobs["eval"], []
    units = {u["unit"]: u for u in ev["units"]}
    if len(units) != len(ev["units"]) or len(units) != ev["n_units"]:
        raise InputError("jobs_v3.json unit list is inconsistent (duplicate names or n_units)")
    udir = data / "units"
    dirs = sorted(p for p in udir.iterdir() if p.is_dir()) if udir.is_dir() else []
    claims: dict[str, list[str]] = {}
    for d in dirs:
        mf = d / "MANIFEST.json"
        name = json.load(open(mf, encoding="utf-8")).get("unit") if mf.exists() else None
        claims.setdefault(name or f"<no manifest: {d.name}>", []).append(d.name)
    extra = sorted(d.name for d in dirs if d.name not in units)
    if extra:
        problems.append(f"extra units not in jobs_v3.json: {extra}")
    for name, ds in sorted(claims.items(), key=lambda x: str(x[0])):
        if len(ds) > 1:
            problems.append(f"duplicate unit {name}: claimed by directories {ds}")
        elif name in units and ds[0] != name:
            problems.append(f"directory {ds[0]} holds the MANIFEST of unit {name}")
    missing = sorted(n for n in units if not (udir / n).is_dir())
    if missing:
        problems.append(f"missing units ({len(missing)}): {missing}")
    n_ep = 0
    for name, u in units.items():
        d = udir / name
        if not d.is_dir():
            continue
        mf = d / "MANIFEST.json"
        if not mf.exists():
            problems.append(f"{name}: no MANIFEST.json")
            continue
        m = json.load(open(mf, encoding="utf-8"))
        exp = _expected_keys(u, ev)
        n_exp = ev["validation_episodes_per_unit"] if u["block"] == "validation" else ev["episodes_per_unit"]
        assert len(exp) == n_exp
        if m.get("unit") != name or not m.get("complete") or bool(m.get("dry_run")):
            problems.append(f"{name}: MANIFEST not complete, a dry run, or for another unit")
        if m.get("jobs_sha256") != V.FROZEN_JOBS_V3_SHA256:
            problems.append(f"{name}: MANIFEST jobs_sha256 {m.get('jobs_sha256')} != frozen")
        if m.get("n_episodes") != n_exp:
            problems.append(f"{name}: MANIFEST n_episodes {m.get('n_episodes')} != planned {n_exp}")
        files = m.get("files", {})
        need = {"episodes.csv", "greens.csv.gz"} | ({"forced_greens.csv.gz"} if u["mode"] == "v3" else set())
        if need - set(files):
            problems.append(f"{name}: files missing from MANIFEST {sorted(need - set(files))}")
        bad = [f for f, h in files.items() if not (d / f).exists() or sha256(d / f) != h]
        if bad:
            problems.append(f"{name}: sha256 mismatch or missing file {bad}")
            continue
        e = pd.read_csv(d / "episodes.csv", dtype={"window": str})
        keys = sorted(zip(e["density"].astype(str), e["seed"].astype(int), e["window"].astype(str).str.zfill(4)))
        if len(e) != n_exp:
            problems.append(f"{name}: {len(e)} episodes, planned {n_exp}")
        if len(set(keys)) != len(keys):
            problems.append(f"{name}: duplicate episodes (density, seed, window) in episodes.csv")
        if keys != exp:
            problems.append(f"{name}: episode (density, seed, window) set differs from the plan")
        if set(e["label"].astype(str)) != {u["label"]} or set(e["unit"].astype(str)) != {name}:
            problems.append(f"{name}: rows carry another label/unit")
        n_ep += len(e)
    if not problems and n_ep != ev["n_episodes"]:
        problems.append(f"{n_ep} episodes in total, planned {ev['n_episodes']}")
    problems += _check_models(data, jobs)
    if problems:
        raise InputError("completeness check failed:\n  " + "\n  ".join(problems))


def _check_models(data: Path, jobs: dict) -> list[str]:
    """Training collapse.csv (D10 probe) present + sha256; MODELS.json consistent with the units."""
    out, tr = [], jobs["train"]
    mj = data / "eval" / "MODELS.json"
    models = json.load(open(mj, encoding="utf-8"))["models"] if mj.exists() else None
    if models is None:
        out.append("eval/MODELS.json missing")
    for r in tr["runs"]:
        d = data / "train" / r["run"]
        mf = d / "MANIFEST.json"
        if not mf.exists() or not (d / "collapse.csv").exists():
            out.append(f"train/{r['run']}: MANIFEST.json or collapse.csv missing")
            continue
        m = json.load(open(mf, encoding="utf-8"))
        if m.get("files", {}).get("collapse.csv") != sha256(d / "collapse.csv"):
            out.append(f"train/{r['run']}: collapse.csv sha256 != MANIFEST")
        if models is not None and models.get(r["run"], {}).get("model_sha256") != m.get("files", {}).get("final.zip"):
            out.append(f"train/{r['run']}: final.zip sha256 differs between MANIFEST and eval/MODELS.json")
    for u in jobs["eval"]["units"]:
        mf = data / "units" / u["unit"] / "MANIFEST.json"
        if u["kind"] != "rl" or not mf.exists():
            continue
        got = json.load(open(mf, encoding="utf-8")).get("model_sha256")
        src = u["model"]
        want = (models or {}).get(src["run"], {}).get("model_sha256") if src["source"] == "v3_train" \
            else src["model_sha256"]
        if got != want:
            out.append(f"{u['unit']}: MANIFEST model_sha256 {got} != expected {want}")
    return out


def verify_inputs(data: Path, jobs_path: Path = JOBS, plan_path: Path = PLAN) -> dict:
    """All guards (1-3) in order; returns the job list. Raises InputError on any mismatch."""
    jobs = check_jobs_sha(Path(jobs_path), Path(plan_path))
    check_seeds(Path(data), jobs, Path(jobs_path))
    check_completeness(Path(data), jobs)
    return jobs


# ── loading ─────────────────────────────────────────────────────────────────────────────────────
def load_eval(data: Path, jobs: dict):
    """Evaluation units through analyze_phase_c.load (same coercions as Phase C)."""
    ev = jobs["eval"]
    units = [u for u in ev["units"] if u["block"] == "eval"]
    df, status = AN.load(data, {"episodes_per_unit": ev["episodes_per_unit"], "units": units})
    if not status.present.all():
        raise InputError(f"units failed to load: {status[~status.present][['unit', 'reason']].to_dict('records')}")
    return df, status


def read_gz_csv(p: Path) -> pd.DataFrame:
    with gzip.open(p, "rb") as f:
        return pd.read_csv(io.BytesIO(f.read()), dtype={"window": str})


def load_fx(data: Path, jobs: dict):
    """Forced-green records and green logs of the v3 evaluation units."""
    fx, greens = [], []
    for u in jobs["eval"]["units"]:
        if u["block"] != "eval" or u["mode"] != "v3":
            continue
        d = data / "units" / u["unit"]
        for name, acc in (("forced_greens.csv.gz", fx), ("greens.csv.gz", greens)):
            t = read_gz_csv(d / name)
            t["label"], t["scenario"], t["density"] = u["label"], u["scenario"], u["density"]
            acc.append(t)
    cols_fx = ["tag", "seed", "window", "phase", "start", "actuated_s", "end", "extensions"]
    fxd = pd.concat(fx, ignore_index=True) if fx else pd.DataFrame(columns=cols_fx + ["label", "scenario", "density"])
    gd = pd.concat(greens, ignore_index=True) if greens else pd.DataFrame()
    for t in (fxd, gd):
        if len(t):
            t["seed"] = t["seed"].astype(int)
            t["window"] = t["window"].astype(str).str.zfill(4)
    return fxd, gd


# ── selection (PHASE_C_PLAN §1.1 on the 16 v3 models; V3_PLAN §5.4/§5.5) ────────────────────────
def frozen_baselines() -> dict:
    import phase_c_kaggle as PCK              # the select stage's reader, reused
    return PCK.frozen_baseline_means()


def selection(data: Path, jobs: dict, frozen: dict | None = None) -> dict:
    frozen = frozen if frozen is not None else frozen_baselines()
    rows = lambda unit: pd.read_csv(data / "units" / unit / "episodes.csv",          # noqa: E731
                                    dtype={"window": str}).to_dict("records")
    bas, reasons = [], []
    for unit, spec in VAL_BASELINES.items():
        vs = SEL.validation_summary(rows(unit))
        bas.append({"name": spec, **vs})
        f = frozen[spec]
        # identical tolerance to phase_c_kaggle.select_stage
        if abs(vs["car"] - f["car"]) > 5e-4 or abs(vs["tram"] - f["tram"]) > 5e-4 or vs["gridlocks"] != f["gridlocks"]:
            reasons.append(f"baseline {spec} validation means {vs['car']:.4f}/{vs['tram']:.4f}/{vs['gridlocks']} "
                           f"!= frozen {f['car']}/{f['tram']}/{f['gridlocks']}")
    if reasons:
        raise InputError("validation baseline check failed (V3_PLAN §5.4; analysis stops):\n  " + "\n  ".join(reasons))
    ms = []
    for r in jobs["train"]["runs"]:
        name = r["run"]                                  # eps_51xx
        vs = SEL.validation_summary(rows(f"val__v3_{name}"))
        fin = pd.read_csv(data / "train" / name / "collapse.csv", dtype=str, keep_default_na=False)
        fin = fin[fin.checkpoint == "final.zip"]
        if len(fin) != 1:
            raise InputError(f"train/{name}/collapse.csv: no single final.zip row")
        fin = fin.iloc[0]
        al = fin.get("alternation_like", "")
        ms.append({"name": name, **vs, "collapsed": int(fin["collapsed"]),
                   "collapsed_source": "v3 train collapse.csv final.zip (D10 probe, executed actions, v3 mask)",
                   "alternation_like": int(al) if al != "" else "",
                   "alternation_share": fin.get("alternation_share", "")})
    arm = SEL.select_arm(ms, [{"name": b["name"], "car": b["car"], "tram": b["tram"]} for b in bas])
    return {"status": LABEL, "rule": "PHASE_C_PLAN.md §1.1 (unchanged), V3_PLAN §5.5", "baselines": bas,
            "eps": arm, "k_v3": arm["k"], "candidates": arm["candidates"]}


# ── C1/C2/C3 (PHASE_C_PLAN §4 via analyze_phase_c.cond), descriptive ────────────────────────────
DEC_COLS = ["role", "candidate", "k", "level", "scenario", "density", "comparison", "X", "Y",
            "car_diff", "car_lo", "car_hi", "car_n", "tram_diff", "tram_lo", "tram_hi", "tram_n",
            "grid_X", "grid_Y", "n_X", "n_Y", "C1", "C2", "C3", "dominates", "caveat_maxred",
            "caveat_info_parity"]


def decisions(df: pd.DataFrame, sel: dict) -> pd.DataFrame:
    cands = sel["candidates"]
    k = len(cands)
    lvl = AN.level_for(k)
    rows = []
    for c in cands:
        label = f"v3_{c}"
        for scen in AN.SCENS:
            for D in AN.ALL_DENS:
                for comp, (x, y) in AN.COMPS.items():
                    X, Y = (x or label), (y or label)
                    r = AN.cond(df, X, Y, scen, D, lvl)
                    info = bool(D == "3x" and comp in ("H2", "H2rev") and AN._loses_to_mp(df, label, scen, D, lvl))
                    rows.append({"role": "descriptive (exploratory)", "candidate": label, "k": k, "level": lvl,
                                 "scenario": scen, "density": D, "comparison": comp, "X": X, "Y": Y, **r,
                                 "caveat_maxred": True, "caveat_info_parity": info})
    return pd.DataFrame(rows, columns=DEC_COLS)


# ── descriptive tables ──────────────────────────────────────────────────────────────────────────
def _group(label: str) -> str:
    return "v3_eps" if label.startswith("v3_eps_") else "v2_eps" if label.startswith("v2_eps_") else label


def v3_vs_baselines(df: pd.DataFrame) -> pd.DataFrame:
    """Per cell: v3 eps (16 models pooled) and fixed / mp-headlink / replica-3-20."""
    out = []
    d = df.assign(group=df.label.map(_group))
    d = d[d.group.isin(["v3_eps"] + BASELINE_LABELS)]
    for sc, D in CELLS:
        for g in ["v3_eps"] + BASELINE_LABELS:
            x = d[(d.group == g) & (d.scenario == sc) & (d.density == D)]
            if not len(x):
                continue
            num = lambda c: pd.to_numeric(x[c], errors="coerce")        # noqa: E731
            k, n = int(x.gridlock.sum()), len(x)
            lo, hi = AN.cp(k, n)
            out.append({"scenario": sc, "density": D, "controller": g, "models": x.label.nunique(), "n": n,
                        "car_e3_mean": x.car_e3.mean(), "tram_delay_mean": x.tram_delay.mean(),
                        "gridlock": k, "grid_cp_lo": lo, "grid_cp_hi": hi,
                        "collisions": int(num("coll_normal").sum()), "teleports": int(num("teleports").sum()),
                        "signal_check_violations": int(sum(num(c).sum() for c in SIGNAL_VIOL)),
                        **{c: int(num(c).sum()) for c in SIGNAL_VIOL},
                        "internal_collision_warnings": int(num("coll_internal").sum())})
    return pd.DataFrame(out)


def v3_vs_v2(df: pd.DataFrame, k_v3: int, k_eps_phase_c):
    """V3_PLAN §5.5 'v3 vs v2' (i)-(iv), main scenario, per model and pooled."""
    d = df[(df.scenario == "main") & df.label.map(_group).isin(["v3_eps", "v2_eps"])].assign(
        group=lambda x: x.label.map(_group))
    per_model = (d.groupby(["group", "label", "density"])
                 .agg(n=("car_e3", "size"), car_e3_mean=("car_e3", "mean"), tram_delay_mean=("tram_delay", "mean"),
                      gridlock=("gridlock", "sum")).reset_index())
    pooled = []
    for D in V2_DENS:
        r = {"scenario": "main", "density": D}
        for g in ("v3_eps", "v2_eps"):
            pm = per_model[(per_model.group == g) & (per_model.density == D)]
            x = d[(d.group == g) & (d.density == D)]
            for c in ("car_e3", "tram_delay"):                                    # (i)
                v = pm[f"{c}_mean"]
                r.update({f"{g}_{c}_median": v.median(), f"{g}_{c}_min": v.min(), f"{g}_{c}_max": v.max()})
            k, n = int(x.gridlock.sum()), len(x)                                  # (iii)
            lo, hi = AN.cp(k, n)
            r.update({f"{g}_models": len(pm), f"{g}_gridlock": k, f"{g}_n": n, f"{g}_grid_cp_lo": lo,
                      f"{g}_grid_cp_hi": hi, f"{g}_models_0_gridlock": int((pm.gridlock == 0).sum())})
        # (ii) across-model mean per (seed, window); a pair counts only if all models of the group
        # have a value there (otherwise NaN, dropped by analyze_phase_c.paired, n reported)
        am = []
        for g in ("v3_eps", "v2_eps"):
            x = d[(d.group == g) & (d.density == D)]
            nm = x.label.nunique()
            a =x.groupby(["seed", "window"]).agg(car_e3=("car_e3", "mean"), tram_delay=("tram_delay", "mean"),
                                                  n_car=("car_e3", "count"), n_tram=("tram_delay", "count"))
            a.loc[a.n_car < nm, "car_e3"] = np.nan
            a.loc[a.n_tram < nm, "tram_delay"] = np.nan
            am.append(a.reset_index().assign(label=g, scenario="main", density=D))
        am = pd.concat(am, ignore_index=True)
        for c in ("car_e3", "tram_delay"):
            m, lo, hi, n = AN.paired(am, "v3_eps", "v2_eps", "main", D, c, 0.95)
            r.update({f"d_{c}_mean": m, f"d_{c}_lo": lo, f"d_{c}_hi": hi, f"d_{c}_n": n})
        r.update({"k_v3": k_v3, "k_eps_phase_c": k_eps_phase_c})                  # (iv)
        pooled.append(r)
    return per_model, pd.DataFrame(pooled)


# ── forced-green diagnostics (V3_PLAN §5.5, §5.6) ───────────────────────────────────────────────
def forced_green_diagnostics(ep: pd.DataFrame, fx: pd.DataFrame, greens: pd.DataFrame):
    """Per cell (scenario x density) over the v3 evaluation episodes.
    ep: v3 episode rows; fx: forced_greens records; greens: green logs (for the full green length).
    'actuated_s' = the length of the green at the end of its forced actuation (as logged); the
    green may continue afterwards under normal control, so the full green length is also given
    (join with the green log on seed, window, phase, start)."""
    rows, lengths = [], []
    num = lambda x, c: pd.to_numeric(x[c], errors="coerce") if c in x else pd.Series(dtype=float)  # noqa: E731
    for sc, D in CELLS:
        e = ep[(ep.scenario == sc) & (ep.density == D)]
        if not len(e):
            continue
        f = fx[(fx.scenario == sc) & (fx.density == D)].copy()
        n_fx = len(f)
        f["actuated_s"] = pd.to_numeric(f["actuated_s"], errors="coerce")
        f["extensions"] = pd.to_numeric(f["extensions"], errors="coerce").fillna(0).astype(int)
        # consistency with the per-episode counters (fx rows per episode vs fx_starts)
        per_ep = f.groupby(["label", "seed", "window"]).size()
        starts = e.set_index(["label", "seed", "window"])["fx_starts"].astype(int) if "fx_starts" in e else None
        mism = int((starts.sub(per_ep.reindex(starts.index).fillna(0).astype(int)) != 0).sum()) \
            if starts is not None else None
        r = {"status": LABEL, "scenario": sc, "density": D, "episodes": len(e), "models": e.label.nunique(),
             "forced_greens": n_fx, "forced_greens_per_episode": n_fx / len(e),
             "episodes_with_forced_green": int(per_ep.reindex(e.set_index(["label", "seed", "window"]).index)
                                               .fillna(0).gt(0).sum()),
             "fx_starts_sum": int(num(e, "fx_starts").sum()),
             "episodes_fx_count_mismatch": mism,
             "extended_past_8s": int((f.extensions > 0).sum()),
             "extended_share": (f.extensions > 0).mean() if n_fx else np.nan,
             "extension_decisions": int(f.extensions.sum()),
             "fx_ext_points_sum": int(num(e, "fx_ext_points").sum())}
        for k in FX_ENDS:
            c = int((f["end"] == k).sum())
            r[f"end_{k}"] = c
            r[f"end_{k}_share"] = c / n_fx if n_fx else np.nan
        a = f.actuated_s.dropna()
        r.update({"actuated_s_mean": a.mean() if len(a) else np.nan,
                  **{f"actuated_s_{q}": (float(np.percentile(a, p)) if len(a) else np.nan)
                     for q, p in (("min", 0), ("p25", 25), ("median", 50), ("p75", 75), ("max", 100))},
                  "actuated_s_total": float(a.sum())})
        if len(greens) and n_fx:
            g = greens[(greens.scenario == sc) & (greens.density == D)][
                ["label", "seed", "window", "phase", "start", "dur"]]
            j = f.merge(g, on=["label", "seed", "window", "phase", "start"], how="left")
            dur = pd.to_numeric(j["dur"], errors="coerce")
            r.update({"green_len_matched": int(dur.notna().sum()), "green_len_unmatched": int(dur.isna().sum()),
                      "green_len_mean": dur.mean(), "green_len_median": dur.median(), "green_len_max": dur.max()})
        else:
            r.update({"green_len_matched": 0, "green_len_unmatched": n_fx, "green_len_mean": np.nan,
                      "green_len_median": np.nan, "green_len_max": np.nan})
        for p in ("P1", "P2", "P3", "P4"):
            r[f"maxred_firings_{p}"] = int(num(e, f"maxred_firings_{p}").sum())
        r["maxred_firings"] = int(num(e, "maxred_firings").sum())
        r["fx_end_tram_force_sum"] = int(num(e, "fx_end_tram_force").sum())
        r["tram_delay_during_forced_green"] = "not recorded"
        r["trams_affected_during_forced_green"] = "not recorded"
        rows.append(r)
        if n_fx:
            lc = f.groupby(["end", "actuated_s"]).size().reset_index(name="count")
            lengths.append(lc.assign(scenario=sc, density=D)[["scenario", "density", "end", "actuated_s", "count"]])
    lens = pd.concat(lengths, ignore_index=True) if lengths else \
        pd.DataFrame(columns=["scenario", "density", "end", "actuated_s", "count"])
    return pd.DataFrame(rows), lens


# ── output ──────────────────────────────────────────────────────────────────────────────────────
def write_csv(df: pd.DataFrame, path: Path) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# {LABEL}\n")
        df.to_csv(f, index=False, lineterminator="\n")


def _f(x, nd=2, sign=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "nan"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def _script_commit() -> str:
    try:
        r = subprocess.run(["git", "log", "-1", "--format=%H", "--", str(Path(__file__).resolve())],
                           cwd=str(REPO), capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or "unknown"
    except Exception:                                    # noqa: BLE001
        return "unknown"


def report(out: Path, status, sel, dec, sr, vb, grid, saf, v2m, v2p, fxc, cpu_ok, k_eps_pc) -> None:
    k = sel["k_v3"]
    L = [f"# v3 results — {LABEL}", "",
         f"**{LABEL}.** v3 was designed after the Phase C results were known (PREREGISTRATION Amendment 5). "
         "Nothing here can overturn, qualify or re-open the Phase C verdict (\"no eligible RL candidate\"), "
         "and no v3 result is a confirmatory test of §9. Any positive finding is a hypothesis for a future, "
         "separately pre-registered study with fresh seeds.", "",
         "**PROVISIONAL** demand and network. 3x = **3x demand stress test**. Generated by "
         f"`rl/real_plan_study/v3/analyze_v3.py` (commit `{_script_commit()}`) implementing V3_PLAN.md §5.5.", "",
         f"Units: **{int(status.present.sum())}/{len(status)}** evaluation units loaded (all 180 units of "
         f"jobs_v3.json verified present, complete and hash-checked before any computation; jobs sha256 "
         f"`{V.FROZEN_JOBS_V3_SHA256}`). CPU of every evaluation unit `{AN.REQUIRED_CPU}`: **{cpu_ok}**.", "",
         "## Caveats (printed with every result)", "",
         f"- {MAXRED_CAVEAT_V3}.", f"- {AN.INFO_CAVEAT}.", "- PROVISIONAL demand and network.", "",
         "## Validation baselines vs frozen_baselines.yaml", "",
         "| baseline | car E3 | tram | gridlocks |", "|---|---|---|---|"]
    for b in sel["baselines"]:
        L.append(f"| {b['name']} | {b['car']:.4f} | {b['tram']:.4f} | {b['gridlocks']} |")
    L += ["", "Equal to the frozen means (|Δ| ≤ 0.0005, 0 gridlocks): **PASS** (otherwise the analysis stops).", "",
          f"## Eligibility and candidates (PHASE_C_PLAN §1.1 unchanged; {LABEL})", "",
          "| model | car E3 | tram | gridlocks | coll | tele | collapsed | alternation-like (share) | eligible | "
          "non-dominated | candidate | dominated by |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in sel["eps"]["models"]:
        L.append(f"| v3_{m['name']} | {m['car']:.3f} | {m['tram']:.3f} | {m['gridlocks']} | {m['collisions']} | "
                 f"{m['teleports']} | {m['collapsed']} | {m['alternation_like']} ({m['alternation_share']}) | "
                 f"{m['eligible']} | {m['non_dominated']} | {m['candidate']} | {m['dominated_by']} |")
    L += ["", f"**k_v3 = {k}** {sel['candidates']} (Phase C select stage k_eps = {k_eps_pc}, a different model "
          "set; context only).", ""]
    if k == 0:
        L += ["**No eligible v3 candidate.** C1/C2/C3 are not computed; only seed robustness is given "
              "(V3_PLAN §5.5).", ""]
    else:
        L += [f"## C1 / C2 / C3 (descriptive, not decision tests; level {AN.level_for(k):.5f} = 1 − 0.05/k_v3)", ""]
        for sc in AN.SCENS:
            for D in AN.ALL_DENS:
                L += [f"### {sc} {D}" + (" (3x demand stress test)" if D == "3x" else ""), ""]
                L += AN.dec_table(dec[(dec.scenario == sc) & (dec.density == D)]) + [""]
                if D == "3x":
                    g = grid[(grid.scenario == sc) & (grid.density == "3x")]
                    L += ["Gridlock share at 3x: " + "; ".join(f"{r.label} {r.gridlock}/{r.n}" for _, r in g.iterrows()
                                                               if r.label in [f"v3_{c}" for c in sel["candidates"]]
                                                               + [REPLICA, MP]), ""]
        if dec.caveat_info_parity.any():
            L += [f"Caveat (binding where flagged): {AN.INFO_CAVEAT}.", ""]
    L += ["## Seed robustness (all 16 v3 models; fraction of the 40 seed-windows meeting C1∧C2∧C3)", ""]
    if len(sr):
        t = sr.groupby(["scenario", "density", "comparison"]).all_frac.agg(["count", "mean", "median", "max"]).reset_index()
        L += ["| scenario | density | test | models | mean | median | max |", "|---|---|---|---|---|---|---|"]
        for _, r in t.iterrows():
            L.append(f"| {r.scenario} | {r.density} | {r.comparison} | {r['count']} | {r['mean']:.3f} | "
                     f"{r['median']:.3f} | {r['max']:.3f} |")
        L.append("")
    L += ["## v3 eps vs baselines (seeds 20001–20020 × 0809/1700; v3 = 16 models pooled)", "",
          "| scenario | density | controller | n | car E3 | tram | gridlocks [CP 95 %] | collisions | teleports | "
          "signal-check violations | internal collision warnings |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in vb.iterrows():
        L.append(f"| {r.scenario} | {r.density} | {r.controller} | {r.n} | {_f(r.car_e3_mean)} | "
                 f"{_f(r.tram_delay_mean)} | {r.gridlock} [{r.grid_cp_lo}, {r.grid_cp_hi}] | {r.collisions} | "
                 f"{r.teleports} | {r.signal_check_violations} | {r.internal_collision_warnings} |")
    L += ["", "Signal-check violations = conflict + green→red + red→yellow + min-green + max-green violations. "
          "Per-episode Clopper–Pearson safety rates: `safety.csv`; per-model tables: `summary.csv`.", "",
          "## v3 vs v2 (main scenario, eps arm, seeds 20001–20020; group level, models not paired)", "",
          "| density | car E3 per-model means v3: median [min, max] | v2: median [min, max] | "
          "tram v3: median [min, max] | v2: median [min, max] |", "|---|---|---|---|---|"]
    for _, r in v2p.iterrows():
        mm = lambda g, c: f"{_f(r[f'{g}_{c}_median'])} [{_f(r[f'{g}_{c}_min'])}, {_f(r[f'{g}_{c}_max'])}]"  # noqa: E731
        L.append(f"| {r.density} | {mm('v3_eps', 'car_e3')} | {mm('v2_eps', 'car_e3')} | "
                 f"{mm('v3_eps', 'tram_delay')} | {mm('v2_eps', 'tram_delay')} |")
    L += ["", "| density | Δ car E3 (v3 − v2 across-model means) [95 % t CI] (n) | Δ tram [95 % CI] (n) | "
          "gridlocks v3 [CP 95 %] | gridlocks v2 [CP 95 %] | models 0 gridlock v3 / v2 | k_v3 | Phase C k_eps |",
          "|---|---|---|---|---|---|---|---|"]
    for _, r in v2p.iterrows():
        L.append(f"| {r.density} | {_f(r.d_car_e3_mean, sign=True)} [{_f(r.d_car_e3_lo, sign=True)}, "
                 f"{_f(r.d_car_e3_hi, sign=True)}] ({r.d_car_e3_n}) | {_f(r.d_tram_delay_mean, sign=True)} "
                 f"[{_f(r.d_tram_delay_lo, sign=True)}, {_f(r.d_tram_delay_hi, sign=True)}] ({r.d_tram_delay_n}) | "
                 f"{r.v3_eps_gridlock}/{r.v3_eps_n} [{r.v3_eps_grid_cp_lo}, {r.v3_eps_grid_cp_hi}] | "
                 f"{r.v2_eps_gridlock}/{r.v2_eps_n} [{r.v2_eps_grid_cp_lo}, {r.v2_eps_grid_cp_hi}] | "
                 f"{r.v3_eps_models_0_gridlock} / {r.v2_eps_models_0_gridlock} | {r.k_v3} | {r.k_eps_phase_c} |")
    L += ["", "Per-model means: `v3_vs_v2_models.csv`.", "",
          "## Forced-green diagnostics (v3 evaluation episodes, 16 models pooled per cell)", "",
          "| scenario | density | forced greens (per episode) | extended past 8 s | gap-out | max-out | tram force | "
          "other | episode end | actuated s median [p25, p75] (min–max) | full green s median | max-red firings "
          "P1/P2/P3/P4 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in fxc.iterrows():
        sh = lambda k: f"{r[f'end_{k}']} ({_f(r[f'end_{k}_share'] * 100 if r.forced_greens else np.nan, 1)} %)"  # noqa: E731
        L.append(f"| {r.scenario} | {r.density} | {r.forced_greens} ({_f(r.forced_greens_per_episode)}) | "
                 f"{r.extended_past_8s} ({_f(r.extended_share * 100 if r.forced_greens else np.nan, 1)} %) | "
                 f"{sh('gap')} | {sh('max')} | {sh('tram_force')} | {sh('other')} | {sh('episode_end')} | "
                 f"{_f(r.actuated_s_median, 1)} [{_f(r.actuated_s_p25, 1)}, {_f(r.actuated_s_p75, 1)}] "
                 f"({_f(r.actuated_s_min, 0)}–{_f(r.actuated_s_max, 0)}) | {_f(r.green_len_median, 1)} | "
                 f"{r.maxred_firings_P1}/{r.maxred_firings_P2}/{r.maxred_firings_P3}/{r.maxred_firings_P4} |")
    if len(fxc) and fxc.episodes_fx_count_mismatch.fillna(0).astype(int).sum():
        L += ["", f"**Integrity note:** {int(fxc.episodes_fx_count_mismatch.sum())} episode(s) where the number of "
                  "forced-green records differs from the episode's fx_starts counter (see forced_green_cells.csv)."]
    L += ["", "actuated s = length of the forced green when its actuation ended (as logged); the green can "
          "continue afterwards under normal control, hence the full green length from the green log. "
          "Length distribution per end reason: `forced_green_lengths.csv`.", "",
          "### Tram delay accrued while an actuated forced green was active", "", TRAM_DURING_FX_NOTE, "",
          "Full tables: `summary.csv`, `safety.csv`, `gridlock_by_density.csv`, `seed_robustness.csv`, "
          "`decisions.csv`, `selection.csv`, `v3_vs_baselines.csv`, `v3_vs_v2_pooled.csv`, "
          "`forced_green_cells.csv`, `units_status.csv`, `per_episode.csv`."]
    (out / "RESULTS_V3.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=f"v3 analysis — {LABEL}")
    ap.add_argument("--data", required=True, help="v3_exploratory layout: units/, train/, eval/")
    ap.add_argument("--jobs", default=str(JOBS))
    ap.add_argument("--plan", default=str(PLAN))
    ap.add_argument("--phase-c-selection", default=str(PHASE_C_SELECTION))
    ap.add_argument("--out", default=str(V3_DIR))
    a = ap.parse_args(argv)
    data, out = Path(a.data), Path(a.out)
    try:
        jobs = verify_inputs(data, Path(a.jobs), Path(a.plan))          # guards 1-3
        sel = selection(data, jobs)                                      # guard 4 inside
        df, status = load_eval(data, jobs)
        fx, greens = load_fx(data, jobs)
    except InputError as e:
        sys.exit(f"analyze_v3: ABORT, nothing computed or written.\n{e}")
    k_eps_pc = json.load(open(a.phase_c_selection, encoding="utf-8"))["k_primary"]
    out.mkdir(parents=True, exist_ok=True)
    cpu_ok = bool(len(status) and (status.cpu == AN.REQUIRED_CPU).all())
    dec = decisions(df, sel)
    v3_labels = [f"v3_{r['run']}" for r in jobs["train"]["runs"]]
    sr = AN.seed_robustness(df, v3_labels)
    vb = v3_vs_baselines(df)
    grid = AN.gridlock_table(df)
    saf = AN.safety(df)
    v2m, v2p = v3_vs_v2(df, sel["k_v3"], k_eps_pc)
    fxc, fxl = forced_green_diagnostics(df[df.label.isin(v3_labels)], fx, greens)
    write_csv(status, out / "units_status.csv")
    write_csv(df, out / "per_episode.csv")
    write_csv(pd.DataFrame(sel["eps"]["models"]).assign(label=lambda x: "v3_" + x.name), out / "selection.csv")
    write_csv(dec, out / "decisions.csv")
    write_csv(sr, out / "seed_robustness.csv")
    write_csv(AN.summary(df), out / "summary.csv")
    write_csv(vb, out / "v3_vs_baselines.csv")
    write_csv(saf, out / "safety.csv")
    write_csv(grid, out / "gridlock_by_density.csv")
    write_csv(v2m, out / "v3_vs_v2_models.csv")
    write_csv(v2p, out / "v3_vs_v2_pooled.csv")
    write_csv(fxc, out / "forced_green_cells.csv")
    write_csv(fxl, out / "forced_green_lengths.csv")
    report(out, status, sel, dec, sr, vb, grid, saf, v2m, v2p, fxc, cpu_ok, k_eps_pc)
    print(f"{LABEL}: episodes {len(df)}; k_v3={sel['k_v3']} {sel['candidates']}; wrote {out}")
    return sel


if __name__ == "__main__":
    main()

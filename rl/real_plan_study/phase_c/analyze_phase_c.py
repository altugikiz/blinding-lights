"""
analyze_phase_c.py — Phase C analysis, exactly PHASE_C_PLAN.md §4 (PREREGISTRATION §8, §9, §11,
Amendments 1 a, 2 b, 2a addendum, 4 A/B). Code reference for the statistics:
rl/analysis/study_d_test.py (`paired`, `cond`, `cp`, `seed_robustness`).

Input  (--data): a directory laid out like kaggle-runs rl/results/real_plan_study/phase_c/:
         units/<unit>/{episodes.csv, MANIFEST.json}, select/SELECTION.json, gates/*.json
       (--jobs): the frozen jobs.json (default: the repository copy).
Output (--out):  RESULTS_PHASE_C.md, per_episode.csv, summary.csv, decisions.csv,
         seed_robustness.csv, gridlock_by_density.csv, safety.csv, v1_vs_v2.csv,
         eps_vs_faithful.csv, cpu.csv, failure_criteria.json.

Confirmatory: v2 eps candidates (SELECTION.json), main scenario 1x and 2x, H1/H1-rev (vs
replica:3:20) and H2/H2-rev (vs mp:headlink), level 1 - 0.05/k. Everything else is labelled
secondary (sens 1x/2x, same tests) or descriptive (3x, faithful arm, v1, fixed-time).
Missing data is reported as missing, never filled. Nothing is simulated here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.stats as st

REPO = Path(__file__).resolve().parents[3]
JOBS = REPO / "rl" / "results" / "real_plan_study" / "phase_c" / "jobs.json"
REPLICA, MP, FIXED = "replica-3-20", "mp-headlink", "fixed"
PRIMARY_DENS = ["1x", "2x"]
ALL_DENS = ["1x", "2x", "3x"]
SCENS = ["main", "sens"]
REQUIRED_CPU = "Intel(R) Xeon(R) CPU @ 2.20GHz"
C1_MARGIN = 0.5
COMPS = {"H1": (None, REPLICA), "H1rev": (REPLICA, None), "H2": (None, MP), "H2rev": (MP, None)}
MAXRED_CAVEAT = ("max-red asymmetry: the RL v2 mask has the max-red service guarantee, the baselines "
                 "keep their own structural guarantees (Amendment 4 B, Limitation)")
INFO_CAVEAT = ("information parity: near saturation mp:headlink reads the head vehicle's next movement, "
               "which the RL observation lacks (Amendment 2a addendum, Caveat)")


# ── statistics (as rl/analysis/study_d_test.py) ─────────────────────────────────────────────────
def cp(k: int, n: int, a: float = 0.05):
    """Clopper-Pearson two-sided (1 - a) interval (study_d_test.cp)."""
    if n == 0:
        return float("nan"), float("nan")
    lo = 0.0 if k == 0 else st.beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else st.beta.ppf(1 - a / 2, k + 1, n - k)
    return round(float(lo), 4), round(float(hi), 4)


def paired(df, A, B, scen, D, col, level):
    """Paired X - Y by (seed, window): mean, CI lo, CI hi, n (t interval, ddof 1)."""
    a = df[(df.label == A) & (df.scenario == scen) & (df.density == D)].set_index(["seed", "window"])[col]
    b = df[(df.label == B) & (df.scenario == scen) & (df.density == D)].set_index(["seed", "window"])[col]
    j = pd.concat([a, b], axis=1, join="inner").dropna()
    j.columns = ["a", "b"]
    d = (j.a - j.b).values.astype(float)
    n = len(d)
    if n == 0:
        return float("nan"), float("nan"), float("nan"), 0
    m = float(d.mean())
    h = float(st.t.ppf(1 - (1 - level) / 2, n - 1) * d.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    return m, m - h, m + h, n


def cond(df, X, Y, scen, D, level):
    """X dominates Y: C1 car CI hi < +0.5, C2 tram CI hi < 0, C3 gridlocks X <= Y."""
    ce = paired(df, X, Y, scen, D, "car_e3", level)
    tr = paired(df, X, Y, scen, D, "tram_delay", level)
    sel = lambda L: df[(df.label == L) & (df.scenario == scen) & (df.density == D)]   # noqa: E731
    gX, gY = int(sel(X).gridlock.sum()), int(sel(Y).gridlock.sum())
    c1 = bool(ce[2] < C1_MARGIN)
    c2 = bool(tr[2] < 0.0)
    c3 = gX <= gY
    return {"car_diff": ce[0], "car_lo": ce[1], "car_hi": ce[2], "car_n": ce[3],
            "tram_diff": tr[0], "tram_lo": tr[1], "tram_hi": tr[2], "tram_n": tr[3],
            "grid_X": gX, "grid_Y": gY, "n_X": len(sel(X)), "n_Y": len(sel(Y)),
            "C1": c1, "C2": c2, "C3": c3, "dominates": bool(c1 and c2 and c3)}


def level_for(k: int) -> float:
    return 1 - 0.05 / max(k, 1)


# ── loading ─────────────────────────────────────────────────────────────────────────────────────
def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(data: Path, jobs: dict):
    frames, status = [], []
    n_exp = jobs["episodes_per_unit"]
    for u in jobs["units"]:
        d = data / "units" / u["unit"]
        s = {"unit": u["unit"], "label": u["label"], "present": False, "reason": ""}
        mf = d / "MANIFEST.json"
        if not mf.exists():
            s["reason"] = "missing"
            status.append(s)
            continue
        m = json.load(open(mf, encoding="utf-8"))
        bad = [f for f, h in m["files"].items() if not (d / f).exists() or sha256(d / f) != h]
        e = pd.read_csv(d / "episodes.csv") if (d / "episodes.csv").exists() else pd.DataFrame()
        s.update(cpu=m.get("cpu"), session=m.get("session_stamp"), lane=m.get("lane"),
                 dry_run=bool(m.get("dry_run")), n=len(e), wall_s=m.get("wall_s"))
        if bad or not m.get("complete") or len(e) != n_exp:
            s["reason"] = f"manifest/sha256 failure {bad}" if bad else f"incomplete ({len(e)}/{n_exp})"
            status.append(s)
            continue
        s["present"] = True
        status.append(s)
        frames.append(e)
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if len(df):
        for c in ("car_e3", "tram_delay"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df["gridlock"] = df["gridlock"].astype(int)
        df["seed"] = df["seed"].astype(int)
        df["window"] = df["window"].astype(str).str.zfill(4)
    return df, pd.DataFrame(status)


def models_of(jobs, design, arm):
    return sorted({u["label"] for u in jobs["units"] if u["kind"] == "rl" and u["design"] == design
                   and u["arm"] == arm})


# ── tables ──────────────────────────────────────────────────────────────────────────────────────
def _num(g, c):
    return pd.to_numeric(g[c], errors="coerce") if c in g else pd.Series(dtype=float)


def summary(df):
    out = []
    for (L, sc, D), g in df.groupby(["label", "scenario", "density"]):
        n, k = len(g), int(g.gridlock.sum())
        lo, hi = cp(k, n)
        ng = g[g.gridlock == 0]
        r = {"label": L, "scenario": sc, "density": D, "n": n,
             "car_e3": g.car_e3.mean(), "car_e3_nogrid": ng.car_e3.mean() if len(ng) else np.nan,
             "tram_delay": g.tram_delay.mean(), "gridlock": k, "grid_share": k / n, "grid_cp_lo": lo,
             "grid_cp_hi": hi}
        for c in ("coll_normal", "coll_internal", "teleports", "viol_conflict", "viol_g_to_r", "viol_r_to_y",
                  "min_green_viol", "max_green_viol", "force_firings", "maxred_firings", "maxred_shadow_points",
                  "maxred_shadow_differs"):
            v = _num(g, c)
            r[f"{c}_sum"] = v.sum() if v.notna().any() else "not recorded (v1 code path)" if c.startswith("maxred") else np.nan
        for c in ("backlog_end", "n_pending_end", "total_delay_s", "delay_zone_completed",
                  "delay_elsewhere_completed", "delay_unfinished", "delay_backlog",
                  "maxq_north", "maxq_east", "maxq_south", "maxq_west",
                  "maxred_north", "maxred_east", "maxred_south", "maxred_west"):
            v = _num(g, c)
            r[f"{c}_mean"] = v.mean() if v.notna().any() else "not recorded (v1 code path)"
        out.append(r)
    return pd.DataFrame(out)


def safety(df):
    ev = {"collision_eps": "coll_normal", "teleport_eps": "teleports", "internal_coll_eps": "coll_internal",
          "force_eps": "force_firings"}
    out = []
    for (L, sc, D), g in df.groupby(["label", "scenario", "density"]):
        n = len(g)
        r = {"label": L, "scenario": sc, "density": D, "n": n}
        for name, c in ev.items():
            k = int((_num(g, c) > 0).sum())
            r[name], (r[f"{name}_cp_lo"], r[f"{name}_cp_hi"]) = k, cp(k, n)
        sig = sum((_num(g, c) > 0) for c in ("viol_conflict", "viol_g_to_r", "viol_r_to_y",
                                            "min_green_viol", "max_green_viol"))
        k = int((sig > 0).sum())
        r["signal_viol_eps"], (r["signal_viol_cp_lo"], r["signal_viol_cp_hi"]) = k, cp(k, n)
        out.append(r)
    return pd.DataFrame(out)


def gridlock_table(df):
    out = []
    for (L, sc, D), g in df.groupby(["label", "scenario", "density"]):
        k, n = int(g.gridlock.sum()), len(g)
        lo, hi = cp(k, n)
        out.append({"label": L, "scenario": sc, "density": D, "gridlock": k, "n": n,
                    "share": round(k / n, 4) if n else np.nan, "cp_lo": lo, "cp_hi": hi})
    return pd.DataFrame(out)


def role_of(arm: str, scen: str, D: str) -> str:
    if arm == "eps" and scen == "main" and D in PRIMARY_DENS:
        return "confirmatory"
    if arm == "eps" and scen == "sens" and D in PRIMARY_DENS:
        return "secondary"
    return "descriptive"


def decisions(df, sel: dict):
    rows = []
    for arm in ("eps", "faithful"):
        cands = sel["arms"][arm]["candidates"]
        k = len(cands)
        lvl = level_for(k)
        for c in cands:
            label = f"v2_{c}"
            for scen in SCENS:
                for D in ALL_DENS:
                    for comp, (x, y) in COMPS.items():
                        X, Y = (x or label), (y or label)
                        r = cond(df, X, Y, scen, D, lvl)
                        mp_cmp = MP in (X, Y)
                        rl_loses = (D == "3x" and mp_cmp and comp in ("H2", "H2rev") and
                                    _loses_to_mp(df, label, scen, D, lvl))
                        rows.append({"arm": arm, "role": role_of(arm, scen, D), "candidate": label, "k": k,
                                     "level": lvl, "scenario": scen, "density": D, "comparison": comp,
                                     "X": X, "Y": Y, **r, "caveat_maxred": True,
                                     "caveat_info_parity": bool(rl_loses)})
    cols = ["arm", "role", "candidate", "k", "level", "scenario", "density", "comparison", "X", "Y",
            "car_diff", "car_lo", "car_hi", "car_n", "tram_diff", "tram_lo", "tram_hi", "tram_n",
            "grid_X", "grid_Y", "n_X", "n_Y", "C1", "C2", "C3", "dominates", "caveat_maxred",
            "caveat_info_parity"]
    return pd.DataFrame(rows, columns=cols)        # columns kept when k = 0 (no candidate)


def _loses_to_mp(df, label, scen, D, lvl) -> bool:
    """Amendment 2a addendum trigger: H2-reverse passes, or higher mean car E3, or more gridlocks."""
    rev = cond(df, MP, label, scen, D, lvl)
    g = lambda L: df[(df.label == L) & (df.scenario == scen) & (df.density == D)]   # noqa: E731
    return bool(rev["dominates"] or g(label).car_e3.mean() > g(MP).car_e3.mean()
                or int(g(label).gridlock.sum()) > int(g(MP).gridlock.sum()))


def failure_criteria(dec: pd.DataFrame, sel: dict) -> dict:
    k = sel["arms"]["eps"]["k"]
    conf = dec[dec.role == "confirmatory"]
    out = {"k": k, "candidates": sel["arms"]["eps"]["candidates"]}
    out["i_no_candidate"] = k == 0
    if k == 0:
        out["ii_no_H1_or_H2"] = out["iii_reverse_everywhere"] = None
    else:
        fwd = conf[conf.comparison.isin(["H1", "H2"])]
        out["ii_no_H1_or_H2"] = not bool(fwd.dominates.any())
        rev = conf[conf.comparison.isin(["H1rev", "H2rev"])]
        every = True
        for c in out["candidates"]:
            for D in PRIMARY_DENS:
                rr = rev[(rev.candidate == f"v2_{c}") & (rev.density == D)]
                every &= bool(rr.dominates.any())
        out["iii_reverse_everywhere"] = every
    out["rl_failure"] = bool(out["i_no_candidate"] or out["ii_no_H1_or_H2"] or out["iii_reverse_everywhere"])
    return out


def seed_robustness(df, labels):
    rows = []
    for L in labels:
        for scen in SCENS:
            for D in ALL_DENS:
                for comp, (x, y) in COMPS.items():
                    X, Y = (x or L), (y or L)
                    a = df[(df.label == X) & (df.scenario == scen) & (df.density == D)].set_index(["seed", "window"])
                    b = df[(df.label == Y) & (df.scenario == scen) & (df.density == D)].set_index(["seed", "window"])
                    idx = a.index.intersection(b.index)
                    if not len(idx):
                        continue
                    dc = a.loc[idx, "car_e3"] - b.loc[idx, "car_e3"]
                    dt = a.loc[idx, "tram_delay"] - b.loc[idx, "tram_delay"]
                    c1, c2 = (dc < C1_MARGIN), (dt < 0.0)
                    c3 = a.loc[idx, "gridlock"].astype(int) <= b.loc[idx, "gridlock"].astype(int)
                    n = len(idx)
                    rows.append({"model": L, "scenario": scen, "density": D, "comparison": comp, "n": n,
                                 "C1_frac": round(c1.sum() / n, 4), "C2_frac": round(c2.sum() / n, 4),
                                 "C3_frac": round(c3.sum() / n, 4), "all_frac": round((c1 & c2 & c3).sum() / n, 4)})
    return pd.DataFrame(rows)


def v1_vs_v2(df, jobs):
    rows = []
    for arm in ("eps", "faithful"):
        for s in range(4101, 4117):
            for scen in SCENS:
                for D in ALL_DENS:
                    g = {v: df[(df.label == f"{v}_{arm}_{s}") & (df.scenario == scen) & (df.density == D)]
                         for v in ("v1", "v2")}
                    if not len(g["v1"]) or not len(g["v2"]):
                        continue
                    r = {"arm": arm, "train_seed": s, "scenario": scen, "density": D}
                    for v in ("v1", "v2"):
                        r.update({f"{v}_car": g[v].car_e3.mean(), f"{v}_tram": g[v].tram_delay.mean(),
                                  f"{v}_grid": int(g[v].gridlock.sum())})
                    r.update(d_car=r["v2_car"] - r["v1_car"], d_tram=r["v2_tram"] - r["v1_tram"],
                             d_grid=r["v2_grid"] - r["v1_grid"])
                    rows.append(r)
    t = pd.DataFrame(rows)
    if len(t):
        agg = (t.groupby(["arm", "scenario", "density"])
               .agg(seeds=("train_seed", "count"), mean_d_car=("d_car", "mean"), mean_d_tram=("d_tram", "mean"),
                    mean_d_grid=("d_grid", "mean"), v2_lower_car=("d_car", lambda x: int((x < 0).sum())),
                    v2_lower_grid=("d_grid", lambda x: int((x < 0).sum()))).reset_index())
        agg["train_seed"] = "all"
        t = pd.concat([t, agg], ignore_index=True)
    return t


def eps_vs_faithful(df):
    rows = []
    for s in range(4101, 4117):
        for scen in SCENS:
            for D in ALL_DENS:
                e = df[(df.label == f"v2_eps_{s}") & (df.scenario == scen) & (df.density == D)]
                f = df[(df.label == f"v2_faithful_{s}") & (df.scenario == scen) & (df.density == D)]
                if not len(e) or not len(f):
                    continue
                rows.append({"train_seed": s, "scenario": scen, "density": D,
                             "d_car": e.car_e3.mean() - f.car_e3.mean(),
                             "d_tram": e.tram_delay.mean() - f.tram_delay.mean(),
                             "d_grid": int(e.gridlock.sum()) - int(f.gridlock.sum())})
    return pd.DataFrame(rows)


# ── report ──────────────────────────────────────────────────────────────────────────────────────
def fmt(x, nd=2):
    return "nan" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{nd}f}"


def dec_table(d: pd.DataFrame) -> list[str]:
    L = ["| candidate | density | test | car X−Y [CI] (n) | C1 | tram X−Y [CI] (n) | C2 | gridlocks X/Y | C3 | dominates |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in d.iterrows():
        L.append(f"| {r.candidate} | {r.density} | {r.comparison} ({r.X} vs {r.Y}) | "
                 f"{fmt(r.car_diff)} [{fmt(r.car_lo)}, {fmt(r.car_hi)}] ({r.car_n}) | {r.C1} | "
                 f"{fmt(r.tram_diff)} [{fmt(r.tram_lo)}, {fmt(r.tram_hi)}] ({r.tram_n}) | {r.C2} | "
                 f"{r.grid_X}/{r.grid_Y} | {r.C3} | **{r.dominates}** |")
    return L


def report(out: Path, df, status, sel, dec, fc, sr, grid, cpu_ok, dry):
    n_units, n_present = len(status), int(status.present.sum())
    k, kf = sel["arms"]["eps"]["k"], sel["arms"]["faithful"]["k"]
    L = ["# Phase C results — real-plan study" + (" — DRY/TEST DATA, NOT FOR ANALYSIS" if dry else ""), "",
         "**PROVISIONAL** (synthetic demand, unverified network; PREREGISTRATION header). 3x = **3x demand "
         "stress test**, near saturation. Generated by `rl/real_plan_study/phase_c/analyze_phase_c.py` "
         "implementing PHASE_C_PLAN.md §4.", "",
         f"Units present: **{n_present}/{n_units}** (missing units are listed in `cpu.csv` and never filled). "
         f"CPU of every present unit `{REQUIRED_CPU}`: **{cpu_ok}**.", "",
         "## Which conclusions are confirmatory", "",
         "- **Confirmatory:** v2 eps arm candidates only, main scenario, 1x and 2x, H1/H1-rev (vs "
         "`replica:3:20`) and H2/H2-rev (vs `mp:headlink`), confidence level 1 − 0.05/k (Bonferroni over "
         "candidates; **no further correction across densities or comparisons**, §9).",
         "- **Secondary:** the same tests in the sensitivity scenario (1x, 2x).",
         "- **Descriptive:** 3x (with gridlock share), the v2 faithful arm, the v1 models "
         "(\"v1: unconstrained 5-action design\"), fixed-time, seed robustness, safety, v1 vs v2.", "",
         f"Caveat on every RL-vs-baseline comparison: {MAXRED_CAVEAT}.", "",
         f"## Selection (validation only): eps k = {k} {sel['arms']['eps']['candidates']}; "
         f"faithful k = {kf} {sel['arms']['faithful']['candidates']}", ""]
    if k == 0:
        L += ["**No eligible RL candidate in the primary arm** (§4a). RL failure criterion (i).", ""]
    else:
        conf = dec[dec.role == "confirmatory"]
        L += [f"## Confirmatory tests (v2 eps, main 1x/2x; level {level_for(k):.5f})", ""] + dec_table(conf) + [""]
    L += ["## RL failure criteria (§11, primary arm)", "", "```", json.dumps(fc, indent=1), "```", ""]
    if k:
        L += ["## Secondary: sensitivity scenario 1x/2x (same tests, same level)", ""] + \
             dec_table(dec[dec.role == "secondary"]) + [""]
        d3 = dec[(dec.arm == "eps") & (dec.density == "3x")]
        L += ["## Descriptive: 3x demand stress test (eps candidates)", ""] + dec_table(d3) + [""]
        if d3.caveat_info_parity.any():
            L += [f"Caveat (binding): {INFO_CAVEAT}.", ""]
    if kf:
        L += ["## Descriptive: v2 faithful arm candidates (own k, own level)", ""] + \
             dec_table(dec[dec.arm == "faithful"]) + [""]
    L += ["## Seed robustness (all 16 models per arm; fraction of 40 seed-windows meeting C1∧C2∧C3)", ""]
    if len(sr):
        sr2 = sr.copy()
        sr2["group"] = sr2.model.str.rsplit("_", n=1).str[0]
        t = (sr2.groupby(["group", "scenario", "density", "comparison"]).all_frac
             .agg(["count", "mean", "median", "max"]).reset_index())
        L += ["| model group | scenario | density | test | models | mean | median | max |", "|---|---|---|---|---|---|---|---|"]
        for _, r in t.iterrows():
            L.append(f"| {r.group} | {r.scenario} | {r.density} | {r.comparison} | {r['count']} | "
                     f"{r['mean']:.3f} | {r['median']:.3f} | {r['max']:.3f} |")
        L.append("")
    L += ["## Gridlock share per density (Clopper–Pearson 95 %)", "",
          "| controller | scenario | density | gridlock / n | CP 95 % |", "|---|---|---|---|---|"]
    for _, r in grid[~grid.label.str.startswith("v1_")].iterrows():
        L.append(f"| {r.label} | {r.scenario} | {r.density} | {r.gridlock}/{r.n} | [{r.cp_lo}, {r.cp_hi}] |")
    L += ["", "v1 models: `gridlock_by_density.csv` (descriptive). Full tables: `summary.csv`, `safety.csv`, "
          "`seed_robustness.csv`, `v1_vs_v2.csv`, `eps_vs_faithful.csv`, `decisions.csv`."]
    (out / "RESULTS_PHASE_C.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--jobs", default=str(JOBS))
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    jobs = json.load(open(a.jobs, encoding="utf-8"))
    sel = json.load(open(data / "select" / "SELECTION.json", encoding="utf-8"))
    df, status = load(data, jobs)
    dry = bool(sel.get("dry_run")) or bool(status.get("dry_run", pd.Series(dtype=bool)).fillna(False).any())
    present = status[status.present]
    cpu_ok = bool(len(present) and (present.cpu == REQUIRED_CPU).all())
    status.to_csv(out / "cpu.csv", index=False, lineterminator="\n")
    df.to_csv(out / "per_episode.csv", index=False, lineterminator="\n")
    summary(df).to_csv(out / "summary.csv", index=False, lineterminator="\n")
    safety(df).to_csv(out / "safety.csv", index=False, lineterminator="\n")
    grid = gridlock_table(df)
    grid.to_csv(out / "gridlock_by_density.csv", index=False, lineterminator="\n")
    dec = decisions(df, sel)
    dec.to_csv(out / "decisions.csv", index=False, lineterminator="\n")
    fc = failure_criteria(dec, sel)
    json.dump(fc, open(out / "failure_criteria.json", "w", encoding="utf-8", newline="\n"), indent=1)
    labels = (models_of(jobs, "v2", "eps") + models_of(jobs, "v2", "faithful")
              + models_of(jobs, "v1", "eps") + models_of(jobs, "v1", "faithful"))
    sr = seed_robustness(df, labels)
    sr.to_csv(out / "seed_robustness.csv", index=False, lineterminator="\n")
    v1_vs_v2(df, jobs).to_csv(out / "v1_vs_v2.csv", index=False, lineterminator="\n")
    eps_vs_faithful(df).to_csv(out / "eps_vs_faithful.csv", index=False, lineterminator="\n")
    report(out, df, status, sel, dec, fc, sr, grid, cpu_ok, dry)
    print(f"episodes {len(df)}; units {int(status.present.sum())}/{len(status)}; k_eps={fc['k']}; "
          f"rl_failure={fc['rl_failure']}; wrote {out}")
    return fc


if __name__ == "__main__":
    main()

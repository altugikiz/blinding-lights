"""
rp_tune_select.py — STEP 4 baseline selection (PREREGISTRATION §6 + Amendment 1 g).

Selection set: main scenario, seeds 101/102 x windows 0809/1700 x densities 1.5x/2x
(8 episodes per configuration). Rule, per baseline family: lowest validation mean car delay
among configurations with 0 validation gridlocks; ties -> lower tram delay -> earlier grid
order; if none has 0 gridlocks: fewest gridlocks, then lowest car delay.
Descriptive densities 1x/2.5x/3x are tabulated but never used for selection.
Writes rl/results/real_plan_study/{frozen_baselines.yaml, TUNING.md, tuning/summary.csv}.
"""
from __future__ import annotations

import csv
import glob
import os
import statistics as stx
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rp_config as C   # noqa: E402

T = C.RES / "tuning"
REPLICA = [f"replica:{g}:{d}" for g in (2, 3, 4, 5) for d in (20, 40, 60)]
MP = ["mp:headlink", "mp:full"]
DENS_SEL = ["1.5x", "2x"]
DENS_DESC = ["1x", "2.5x", "3x"]


def load(sub):
    rows = []
    for f in glob.glob(str(T / sub / "*.csv")):
        if f.endswith("_greens.csv"):
            continue
        if not Path(f[:-4] + ".done").exists():
            raise RuntimeError(f"no completion marker for {f}")
        rows.append(next(csv.DictReader(open(f))))
    return rows


def agg(rows, ctrl, dens):
    R = [r for r in rows if r["controller"] == ctrl and r["density"] in dens]
    f = lambda k: stx.mean(float(r[k]) for r in R)
    return {"n": len(R), "car": f("car_e3"), "tram": f("tram_delay"),
            "grid": sum(int(r["gridlock"]) for r in R),
            "arr": sum(int(r["n_arrived_cars"]) for r in R) / sum(int(r["n_scheduled_cars"]) for r in R),
            "force": sum(int(r["force_firings"]) for r in R),
            "coll": sum(int(r["coll_normal"]) + int(r["coll_internal"]) for r in R),
            "viol": sum(int(r["viol_conflict"]) + int(r["viol_g_to_r"]) + int(r["viol_r_to_y"])
                        + int(r["min_green_viol"]) + int(r["max_green_viol"]) for r in R)}


def select(family, sel):
    order = {c: i for i, c in enumerate(family)}
    zero = [c for c in family if sel[c]["grid"] == 0]
    if zero:
        return min(zero, key=lambda c: (sel[c]["car"], sel[c]["tram"], order[c])), "0-gridlock rule"
    return min(family, key=lambda c: (sel[c]["grid"], sel[c]["car"], order[c])), "fallback (no 0-gridlock config)"


def main():
    rs, rd = load("selection"), load("descriptive")
    assert len(rs) == 112 and len(rd) == 168, (len(rs), len(rd))
    sel = {c: agg(rs, c, DENS_SEL) for c in REPLICA + MP}
    assert all(v["n"] == 8 for v in sel.values())
    desc = {(c, d): agg(rd, c, [d]) for c in REPLICA + MP for d in DENS_DESC}
    pick_r, why_r = select(REPLICA, sel)
    pick_m, why_m = select(MP, sel)
    commit = subprocess.run(["git", "-C", str(C.REPO), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip()
    _, g, d = pick_r.split(":")
    (C.RES / "frozen_baselines.yaml").write_text(
        "# Frozen baseline parameters, real-plan study (PREREGISTRATION §6, Amendment 1 g).\n"
        "# Selected on validation seeds 101/102 x windows 0809/1700 x densities 1.5x/2x (main scenario).\n"
        f"# Selection script rl/real_plan_study/rp_tune_select.py, code at commit {commit}. Do not edit.\n"
        "municipal_replica:\n"
        f"  g_p_s: {int(float(g))}\n  d_det_m: {int(float(d))}\n  spec: \"{pick_r}\"\n  rule: \"{why_r}\"\n"
        f"  validation_mean_car_delay_s: {sel[pick_r]['car']:.3f}\n"
        f"  validation_mean_tram_delay_s: {sel[pick_r]['tram']:.3f}\n"
        f"  validation_gridlocks: {sel[pick_r]['grid']}\n"
        "mp_ptsp_adapted:\n"
        f"  mode: {pick_m.split(':')[1]}\n  tram_detection_m: 100\n  spec: \"{pick_m}\"\n  rule: \"{why_m}\"\n"
        f"  validation_mean_car_delay_s: {sel[pick_m]['car']:.3f}\n"
        f"  validation_mean_tram_delay_s: {sel[pick_m]['tram']:.3f}\n"
        f"  validation_gridlocks: {sel[pick_m]['grid']}\n", newline="\n")   # LF: sha256 recorded in manifests
    with open(T / "summary.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["controller", "set", "density", "n", "car_e3_mean", "tram_delay_mean", "gridlocks",
                    "arrived_frac", "force_firings", "collisions", "signal_violations"])
        for c in REPLICA + MP:
            v = sel[c]
            w.writerow([c, "selection", "1.5x+2x", v["n"], round(v["car"], 3), round(v["tram"], 3), v["grid"],
                        round(v["arr"], 4), v["force"], v["coll"], v["viol"]])
            for dd in DENS_DESC:
                v = desc[(c, dd)]
                w.writerow([c, "descriptive", dd, v["n"], round(v["car"], 3), round(v["tram"], 3), v["grid"],
                            round(v["arr"], 4), v["force"], v["coll"], v["viol"]])
    L = ["| configuration | car delay (s) | tram delay (s) | gridlocks /8 | arrived | 60 s force firings | collisions | signal violations | selected |",
         "|---|---|---|---|---|---|---|---|---|"]
    for c in REPLICA + MP:
        v = sel[c]
        L.append(f"| {c} | {v['car']:.2f} | {v['tram']:.2f} | {v['grid']} | {100*v['arr']:.1f}% | {v['force']} | "
                 f"{v['coll']} | {v['viol']} | {'**yes**' if c in (pick_r, pick_m) else ''} |")
    D = ["| configuration | " + " | ".join(f"{d} car / tram / grid /4" for d in DENS_DESC) + " |",
         "|---|" + "---|" * len(DENS_DESC)]
    for c in REPLICA + MP:
        D.append(f"| {c} | " + " | ".join(
            f"{desc[(c, d)]['car']:.1f} / {desc[(c, d)]['tram']:.1f} / {desc[(c, d)]['grid']}" for d in DENS_DESC) + " |")
    (C.RES / "TUNING.md").write_text(f"""# Baseline tuning (STEP 4, Phase A)

Date 2026-12-06, branch `real-plan-study`. Code at commit {commit}; selection script
`rl/real_plan_study/rp_tune_select.py`. Per-episode outputs: `tuning/selection/` (112 episodes),
`tuning/descriptive/` (168 episodes); aggregate `tuning/summary.csv`. **Validation seeds 101/102
only.** No evaluation seed was used.

**Grids** (PREREGISTRATION §6):
- Municipal replica: g_p ∈ {{2, 3, 4, 5}} s × d_det ∈ {{20, 40, 60}} m (12 configurations).
- MP+pTSP-adapted: mode ∈ {{headlink, full}} (2 configurations), D = 100 m.

**Setup:** main scenario, windows 0809/1700, every shared rule of the scheduler (8 s then 5 s
decisions, yellow 3 + all-red 3, PT on 100 m detection, shared 60 s force), overlay on.

**Selection rule** (§6): lowest validation mean car delay among configurations with 0 validation
gridlocks. Ties go to lower tram delay, then grid order. If no configuration has 0 gridlocks:
fewest gridlocks, then lowest car delay.

**Selection set** (Amendment 1 g): seeds 101/102 × windows 0809/1700 × densities 1.5x/2x =
8 episodes per configuration. Car delay = junction-zone car control delay E3; tram delay =
junction tram delay; means over the 8 episodes.

## Selection set (decides)

{chr(10).join(L)}

**Frozen** (`frozen_baselines.yaml`):
- Municipal replica **{pick_r}** ({why_r}).
- MP+pTSP-adapted **{pick_m}** ({why_m}).

## Descriptive densities (Amendment 1 g: never used for selection)

Same seeds and windows, 4 episodes per cell.

{chr(10).join(D)}

PROVISIONAL inputs (demand, network). Validation numbers are not test results and support no
hypothesis.

**Execution:** MAX_WORKERS=4 under `caffeinate -dimsu`. Run as two batches, the selection set and
the descriptive set, each expected under 10 minutes (226 s and 427 s), on battery power. The 10
minute power threshold was therefore not reached, and no AC check was required.
""")
    print(open(C.RES / "frozen_baselines.yaml").read())
    print("\n".join(L))


if __name__ == "__main__":
    main()

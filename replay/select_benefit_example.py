"""
select_benefit_example.py (branch ambulance-dist) — STEP 2 selection, applied mechanically and
reproducibly from the stored ambulance-final per-episode data (read-only; no SUMO).

Visualisation choice made AFTER inspecting results: among 2x pairs where the priority rule HELPED
(improvement = OFF - ON ambulance zone time-loss > stored precision 0.1 s), pick, per controller
independently, the pair whose improvement is CLOSEST to the median of those POSITIVE improvements.
Ties -> lowest seed, then window 0809<1700, then approach baha_north<meltem_east<baha_south<meltem_west.

Writes replay/demo/benefit_example_selection.json.
"""
from __future__ import annotations
import glob, json, statistics, os, sys
from pathlib import Path
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
PE = REPO/"rl"/"results"/"ambulance_final"/"per_episode"
OUT = REPO/"replay"/"demo"/"benefit_example_selection.json"
CONTROLLERS = ["V3bD_w30_mg60_s0", "MPpTSP"]
WINDOW_ORDER = {"0809": 0, "1700": 1}
APPROACH_ORDER = {"baha_north": 0, "meltem_east": 1, "baha_south": 2, "meltem_west": 3}
PREC = 0.1
ZERO_EPS = PREC / 2.0


def _key(r):
    return (int(r["seed"]), str(r["window"]).zfill(4), r["approach"])


def load(controller, rule):
    rows = {}
    for f in glob.glob(str(PE/f"{controller}_2x_{rule}_*.csv")):
        if f.endswith("_green.csv"):
            continue
        d = pd.read_csv(f).iloc[0].to_dict()
        rows[_key(d)] = d
    return rows


def select_for(controller):
    on, off = load(controller, "on"), load(controller, "off")
    pos = []
    for k in sorted(set(on) & set(off)):
        imp = float(off[k]["amb_timeloss_zone"]) - float(on[k]["amb_timeloss_zone"])
        if imp >= ZERO_EPS:                       # only episodes where the rule helped
            pos.append({"seed": k[0], "window": k[1], "approach": k[2], "improvement": round(imp, 4)})
    pvals = [p["improvement"] for p in pos]
    median = statistics.median(pvals)

    def sortkey(p):
        return (abs(p["improvement"] - median), p["seed"], WINDOW_ORDER[p["window"]], APPROACH_ORDER[p["approach"]])
    ordered = sorted(pos, key=sortkey)
    chosen = ordered[0]
    min_dist = abs(chosen["improvement"] - median)
    tie_break_used = sum(1 for p in pos if abs(abs(p["improvement"] - median) - min_dist) < 1e-9) > 1

    sys.path.insert(0, str(REPO/"rl")); sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
    import eval_ambulance_final as AF
    depart = AF.amb_depart(chosen["seed"], chosen["window"], chosen["approach"])
    return {
        "controller": controller, "density": "2x",
        "n_positive_pairs": len(pos), "median_positive_improvement_s": round(median, 4),
        "selected": {"seed": chosen["seed"], "window": chosen["window"], "approach": chosen["approach"],
                     "improvement_s": chosen["improvement"], "depart_s": depart,
                     "dist_to_median_s": round(min_dist, 4)},
        "tie_break_used": tie_break_used,
        "tie_break_rule": "lowest seed, then window 0809<1700, then approach baha_north<meltem_east<baha_south<meltem_west",
    }


def main():
    sel = {"selection_rule": ("per controller at 2x, among pairs with improvement (OFF-ON ambulance "
                              "zone time-loss) > 0.1 s: pick the pair whose improvement is closest to "
                              "the median of those POSITIVE improvements; ties -> lowest seed, then "
                              "window 0809<1700, then approach baha_north<meltem_east<baha_south<meltem_west"),
           "note": "Visualisation choice made AFTER inspecting results; episodes where the rule did not help are deliberately excluded; not a statistical result.",
           "source": "rl/results/ambulance_final/per_episode/*.csv", "controllers": {}}
    for c in CONTROLLERS:
        sel["controllers"][c] = select_for(c)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(sel, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(sel, indent=1))


if __name__ == "__main__":
    main()

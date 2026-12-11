"""
select_representative.py (branch replay-export) — STEP 1 selection rule, applied mechanically and
reproducibly from the stored ambulance-final per-episode data (read-only; no SUMO).

For each controller independently (V3bD_w30_mg60_s0; MPpTSP) at 2x: compute the paired improvement
(OFF - ON ambulance zone time-loss) for every (seed, window, approach) pair, take the median of
that controller's 2x paired improvements, and select the pair whose improvement is CLOSEST to the
median. Ties -> lowest seed, then first window (0809 before 1700), then approach order
baha_north, meltem_east, baha_south, meltem_west.

Writes replay/demo/representative_selection.json (median, selected pair, improvement, tie-break).
"""
from __future__ import annotations
import glob, json
from pathlib import Path
import statistics
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
PE = REPO/"rl"/"results"/"ambulance_final"/"per_episode"
OUT = REPO/"replay"/"demo"/"representative_selection.json"
CONTROLLERS = ["V3bD_w30_mg60_s0", "MPpTSP"]
WINDOW_ORDER = {"0809": 0, "1700": 1}
APPROACH_ORDER = {"baha_north": 0, "meltem_east": 1, "baha_south": 2, "meltem_west": 3}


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
    on = load(controller, "on")
    off = load(controller, "off")
    pairs = []
    for k in sorted(set(on) & set(off)):
        imp = float(off[k]["amb_timeloss_zone"]) - float(on[k]["amb_timeloss_zone"])
        pairs.append({"seed": k[0], "window": k[1], "approach": k[2], "improvement": round(imp, 4)})
    improvements = [p["improvement"] for p in pairs]
    median = statistics.median(improvements)

    # closest to median; ties by |dist| then seed, window order, approach order
    def sortkey(p):
        return (abs(p["improvement"] - median), p["seed"], WINDOW_ORDER[p["window"]],
                APPROACH_ORDER[p["approach"]])
    ordered = sorted(pairs, key=sortkey)
    chosen = ordered[0]
    # determine whether a tie-break on distance was actually needed
    min_dist = abs(chosen["improvement"] - median)
    n_at_min = sum(1 for p in pairs if abs(abs(p["improvement"] - median) - min_dist) < 1e-9)
    tie_break_used = n_at_min > 1
    # depart (protocol rule) for this pair
    import sys, os
    sys.path.insert(0, str(REPO/"rl"))
    sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
    import eval_ambulance_final as AF
    depart = AF.amb_depart(chosen["seed"], chosen["window"], chosen["approach"])
    return {
        "controller": controller, "density": "2x", "n_pairs": len(pairs),
        "median_improvement_s": round(median, 4),
        "selected": {"seed": chosen["seed"], "window": chosen["window"],
                     "approach": chosen["approach"], "improvement_s": chosen["improvement"],
                     "depart_s": depart, "dist_to_median_s": round(min_dist, 4)},
        "tie_break_used": tie_break_used,
        "tie_break_rule": "lowest seed, then window 0809<1700, then approach baha_north<meltem_east<baha_south<meltem_west",
        "improvements_min_max_mean": [round(min(improvements), 3), round(max(improvements), 3),
                                      round(sum(improvements)/len(improvements), 3)],
    }


def main():
    sel = {"selection_rule": ("per controller at 2x: paired improvement OFF-ON ambulance zone "
                              "time-loss per (seed,window,approach); pick the pair whose improvement "
                              "is closest to the controller's 2x median; ties -> lowest seed, then "
                              "window 0809<1700, then approach baha_north<meltem_east<baha_south<meltem_west"),
           "source": "rl/results/ambulance_final/per_episode/*.csv",
           "controllers": {}}
    for c in CONTROLLERS:
        sel["controllers"][c] = select_for(c)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(sel, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(sel, indent=1))


if __name__ == "__main__":
    main()

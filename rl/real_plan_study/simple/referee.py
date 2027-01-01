"""referee.py - one script that decides whether a trained controller passes (EXPLORATORY).

    python simple/referee.py RUN_DIR [RUN_DIR ...] --out verdict.json          development seeds
    python simple/referee.py RUN_DIR ... --out verdict.json --final LEDGER     final seeds, ONCE

Gates, in order (thresholds only in referee.json, whose sha256 is written into every verdict):
  G0 identity   the simulator reproduces two committed validation episodes exactly
  G1 random     every run has lower car delay than random valid actions at every density
  G2 safety     no gridlock, collision, teleport, signal, min-green or max-green violation
  G3 baselines  paired by (seed, window), all runs averaged per pair, against each baseline:
                car: CI of the difference entirely below 0 -> "better", below +margin ->
                "non-inferior", otherwise "worse/unclear"; tram: CI below +margin -> non-inferior.
                The study's stricter C1/C2/C3 (tram CI below 0) are reported next to it.
All given runs are judged together, so a lucky training seed cannot be picked afterwards.
--final refuses to run if LEDGER already exists; it writes LEDGER before the first episode.
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s_env as E                                             # noqa: E402  (libsumo first)

import argparse                                               # noqa: E402
import csv                                                    # noqa: E402
import hashlib                                                # noqa: E402
import json                                                   # noqa: E402
import multiprocessing as mp                                  # noqa: E402

import numpy as np                                            # noqa: E402
from scipy import stats                                       # noqa: E402

import rp_controllers as K                                    # noqa: E402

CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "referee.json")
CFG = json.load(open(CFG_PATH, encoding="utf-8"))
SAFETY = ("gridlock", "coll_normal", "teleports", "viol_conflict", "viol_g_to_r", "viol_r_to_y",
          "min_green_viol", "max_green_viol")
KEEP = ("density", "seed", "window", "car_e3", "tram_delay", "n_arrived_cars", "n_scheduled_cars",
        "total_delay_s", "delay_zone_completed", "delay_elsewhere_completed", "delay_unfinished",
        "delay_backlog", "n_greens", "force_firings", "maxred_north", "maxred_east",
        "maxred_south", "maxred_west", "coll_internal") + SAFETY


def job(j):
    name, d, s, w, final = j
    if name == "random" or name in CFG["baselines"]:
        ctl = K.RandomMasked(s) if name == "random" else K.build(name)
        row = E.evaluate(lambda o, m, st, det: ctl.decide(m, st, det), d, s, w,
                         tram_rule=(name == "random"), loops=ctl.loop_distances,
                         allow_test_seeds=final)
    else:
        from s_dqn import load_policy
        pol, cfg = load_policy(name)
        row = E.evaluate(pol, d, s, w, tram_rule=bool(cfg["tram_rule"]),
                         forced=bool(cfg["forced"]), allow_test_seeds=final)
    return {"controller": name, **{k: row[k] for k in KEEP}}


def paired(x, y):
    d = np.asarray(x, float) - np.asarray(y, float)
    h = stats.t.ppf(0.5 + CFG["confidence"] / 2, len(d) - 1) * d.std(ddof=1) / len(d) ** 0.5
    return tuple(round(float(v), 3) for v in (d.mean(), d.mean() - h, d.mean() + h))


def judge(rows, runs):
    by = {}
    for r in rows:
        by.setdefault((r["controller"], r["density"]), {})[(r["seed"], r["window"])] = r
    mean = lambda c, d, k: float(np.mean([x[k] for x in by[(c, d)].values()]))    # noqa: E731
    out = {"means": {}, "G1_random": True, "G2_safety": {}, "G3": {}}
    for d in CFG["densities"]:
        for c in ["random", *CFG["baselines"], *runs]:
            out["means"][f"{os.path.basename(c)} {d}"] = [round(mean(c, d, "car_e3"), 2),
                                                          round(mean(c, d, "tram_delay"), 2)]
        for c in runs:
            out["G1_random"] &= mean(c, d, "car_e3") < mean("random", d, "car_e3")
        out["G2_safety"][d] = {k: int(sum(r[k] for c in runs for r in by[(c, d)].values()))
                               for k in SAFETY}
        keys = sorted(by[(runs[0], d)])
        avg = {k: [np.mean([by[(c, d)][p][k] for c in runs]) for p in keys]
               for k in ("car_e3", "tram_delay")}
        for b in CFG["baselines"]:
            car = paired(avg["car_e3"], [by[(b, d)][p]["car_e3"] for p in keys])
            tram = paired(avg["tram_delay"], [by[(b, d)][p]["tram_delay"] for p in keys])
            grid_ok = max(sum(r["gridlock"] for r in by[(c, d)].values()) for c in runs) \
                <= sum(r["gridlock"] for r in by[(b, d)].values())
            out["G3"][f"{b} {d}"] = {
                "car_diff_ci": car, "tram_diff_ci": tram, "n_pairs": len(keys),
                "car": "better" if car[2] < 0 else
                       "non-inferior" if car[2] < CFG["car_margin_s"] else "worse/unclear",
                "tram": "non-inferior" if tram[2] < CFG["tram_noninferiority_margin_s"]
                        else "worse/unclear",
                "runs_with_lower_mean_car": sum(mean(c, d, "car_e3") < mean(b, d, "car_e3")
                                                for c in runs),
                "study_C1": bool(car[2] < CFG["car_margin_s"]), "study_C2": bool(tram[2] < 0),
                "study_C3": bool(grid_ok)}
    prim = [v for k, v in out["G3"].items() if k.split()[1] in CFG["primary_densities"]]
    safe = all(v == 0 for d in CFG["densities"] for v in out["G2_safety"][d].values())
    out["PASS"] = bool(out["G1_random"] and safe and all(
        v["car"] == "better" and v["tram"] == "non-inferior" for v in prim))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--final", default=None, metavar="LEDGER")
    a = ap.parse_args()
    runs = [os.path.abspath(r) for r in a.runs]
    info = {"referee_sha256": hashlib.sha256(open(CFG_PATH, "rb").read()).hexdigest(),
            "mode": "final" if a.final else "development", "status": "EXPLORATORY, PROVISIONAL",
            "models": {os.path.basename(r): hashlib.sha256(
                open(os.path.join(r, "model.pt"), "rb").read()).hexdigest() for r in runs}}
    seeds = CFG["final_seeds"] if a.final else CFG["dev_seeds"]
    if a.final:
        with open(a.final, "x", encoding="utf-8") as f:         # fails if it already exists
            json.dump(info, f, indent=1)
    jobs = [(c, d, s, w, bool(a.final)) for c in ["random", *CFG["baselines"], *runs]
            for d in CFG["densities"] for s in seeds for w in CFG["windows"]]
    with mp.get_context("spawn").Pool(1) as p:                  # generate demand files once
        ident = p.map(job, [(b, "1.5x", 101, "0809", False) for b in CFG["baselines"]])
        p.map(_prepare, [(CFG["densities"], seeds)])
    got = {r["controller"]: [r["car_e3"], r["tram_delay"]] for r in ident}
    info["G0_identity"] = got == CFG["identity"]
    if not info["G0_identity"]:
        raise SystemExit(f"G0 failed: {got} != {CFG['identity']}")
    with mp.get_context("spawn").Pool(a.workers) as p:
        rows = p.map(job, jobs, chunksize=4)
    info.update(judge(rows, runs))
    json.dump(info, open(a.out, "w", encoding="utf-8"), indent=1)
    with open(os.path.splitext(a.out)[0] + "_episodes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["controller", *KEEP]); w.writeheader()
        w.writerows({**r, "controller": os.path.basename(r["controller"])} for r in rows)
    for k, v in info["means"].items():
        print(f"{k:24s} car {v[0]:7.2f}  tram {v[1]:6.2f}")
    for k, v in info["G3"].items():
        print(f"vs {k:18s} car {v['car_diff_ci']} {v['car']:13s} tram {v['tram_diff_ci']} {v['tram']}"
              f"  runs better {v['runs_with_lower_mean_car']}/{len(runs)}")
    print("G1", info["G1_random"], "| G2", info["G2_safety"], "| PASS", info["PASS"])


def _prepare(x):
    for d in x[0]:
        for s in x[1]:
            E.rp_demand.demand_file("main", d, s)


if __name__ == "__main__":
    main()

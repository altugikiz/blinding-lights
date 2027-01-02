"""referee.py - the only place where the multi-junction comparison is decided (EXPLORATORY).

    python rl/multi/referee.py RUN_DIR [RUN_DIR ...] --out verdict.json            development seeds
    python rl/multi/referee.py RUN_DIR ... --out verdict.json --final LEDGER       final seeds, ONCE

All given runs are judged together: per seed their delays are averaged, so no lucky training run can
be picked. Per scenario and level the difference to each tuned classical controller is paired by
seed. Cars are "better" if the confidence interval of the difference lies below 0, "worse" if it lies
above 0, otherwise "unclear". Trams are "no worse" if the interval lies below the margin. Rules and
seeds come from referee.json, whose sha256 is written into the verdict. --final refuses to run if the
ledger file exists.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import multiprocessing as mp
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import env as E  # noqa: E402  (libsumo first)
import controllers as C  # noqa: E402

import numpy as np  # noqa: E402
from scipy import stats  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
RULES = Path(__file__).with_name("referee.json")
CFG = json.loads(RULES.read_text(encoding="utf-8"))


def job(j):
    name, scenario, level, seed = j
    if name == "random":
        pol = C.random_policy(seed)
    elif name == "max_pressure":
        pol = C.longest(C.max_pressure, CFG["baselines"][name]["hold"])
    elif name == "actuated":
        pol = C.make_actuated(CFG["baselines"][name]["gap"])
    else:
        import train
        pol = train.load(name)
    env = E.Env(REPO / CFG["network"], demand=f"demand_{scenario}.json")
    row = C.run(env, pol, level, seed)
    env.close()
    return {"controller": name, "scenario": scenario, "level": level, "seed": seed, **row}


def paired(x, y):
    d = np.asarray(x, float) - np.asarray(y, float)
    h = stats.t.ppf(0.5 + CFG["confidence"] / 2, len(d) - 1) * d.std(ddof=1) / len(d) ** 0.5
    return [round(float(v), 2) for v in (d.mean(), d.mean() - h, d.mean() + h)]


def judge(rows, runs, seeds):
    by = {(r["controller"], r["scenario"], r["level"], r["seed"]): r for r in rows}
    names = ["random", *CFG["baselines"], *runs]
    out = {"means": {}, "comparisons": {}, "better_than_random": True}
    for s in CFG["scenarios"]:
        for lv in CFG["primary_levels"] + CFG["descriptive_levels"]:
            def get(c, k):
                return [by[c, s, lv, q][k] for q in seeds]
            out["means"][f"{s} {lv}"] = {os.path.basename(c): [
                round(float(np.mean(get(c, k))), 1) for k in
                ("car_delay", "tram_delay", "unfinished", "collisions", "collisions_signal")]
                for c in names}
            for c in runs:
                out["better_than_random"] &= bool(np.mean(get(c, "car_delay"))
                                                  < np.mean(get("random", "car_delay")))
            rl = {k: np.mean([get(c, k) for c in runs], 0) for k in ("car_delay", "tram_delay")}
            for b in CFG["baselines"]:
                car = paired(rl["car_delay"], get(b, "car_delay"))
                tram = paired(rl["tram_delay"], get(b, "tram_delay"))
                out["comparisons"][f"{s} {lv} vs {b}"] = {
                    "primary": lv in CFG["primary_levels"], "car_diff_ci": car,
                    "cars": "better" if car[2] < 0 else "worse" if car[1] > 0 else "unclear",
                    "tram_diff_ci": tram,
                    "trams": "no worse" if tram[2] < CFG["tram_margin_s"] else "worse or unclear",
                    "runs_with_lower_mean": int(sum(
                        np.mean(get(c, "car_delay")) < np.mean(get(b, "car_delay")) for c in runs))}
    prim = {k: v for k, v in out["comparisons"].items() if v["primary"]}
    for b in CFG["baselines"]:
        v = [x for k, x in prim.items() if k.endswith(b)]
        out[f"cars better than {b} in all primary cells"] = all(x["cars"] == "better" for x in v)
        out[f"trams no worse than {b} in all primary cells"] = all(x["trams"] == "no worse" for x in v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--final", metavar="LEDGER")
    a = ap.parse_args()
    runs = [os.path.abspath(r) for r in a.runs]
    info = {"status": "EXPLORATORY, PROVISIONAL", "mode": "final" if a.final else "development",
            "rules_sha256": hashlib.sha256(RULES.read_bytes()).hexdigest(),
            "models": {os.path.basename(r): hashlib.sha256(
                (Path(r) / "model.pt").read_bytes()).hexdigest() for r in runs}}
    if a.final:
        with open(a.final, "x", encoding="utf-8") as f:                # fails if it exists
            json.dump(info, f, indent=1)
    seeds = CFG["final_seeds"] if a.final else CFG["dev_seeds"]
    jobs = [(c, s, lv, q) for c in ["random", *CFG["baselines"], *runs] for s in CFG["scenarios"]
            for lv in CFG["primary_levels"] + CFG["descriptive_levels"] for q in seeds]
    with mp.get_context("spawn").Pool(a.workers) as p:
        rows = p.map(job, jobs, chunksize=2)
    with open(Path(a.out).with_suffix(".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows({**r, "controller": os.path.basename(r["controller"])} for r in rows)
    info.update(judge(rows, runs, seeds))
    Path(a.out).write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")
    for k, v in info["comparisons"].items():
        print(f"{k:32s} cars {v['car_diff_ci']} {v['cars']:8s} trams {v['tram_diff_ci']} {v['trams']}")
    print({k: v for k, v in info.items() if "better" in k or "no worse" in k})


if __name__ == "__main__":
    main()

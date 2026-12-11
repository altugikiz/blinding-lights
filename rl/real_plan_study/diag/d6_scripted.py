"""
d6_scripted.py — D6: scripted policies on validation seed(s) to show which behaviours gridlock.
Each episode also records the per-second trace (for first-jam times). Validation seeds only.
Usage: python d6_scripted.py <out_csv> <density> <seed> <policy> [<policy> ...]
  policies: s:hold_max_cycle s:switch_every s:never_pt s:random_switch s:skip_P3 s:skip_P4
            s:skip_P3P4, or any rp_controllers spec (fixed, replica:3:20, mp:headlink, rl_random)
Runs up to MAX_WORKERS=4 episodes in parallel (one process each).
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
TR = HERE.parents[1] / "results" / "real_plan_study" / "diagnosis" / "traces"
MAX_WORKERS = 4
KEYS = ["car_e3", "tram_delay", "gridlock", "n_arrived_cars", "n_scheduled_cars", "force_firings",
        "decisions", "n_greens", "delay_backlog", "coll_normal", "teleports"]


def child(spec, dens, seed, tag):
    sys.path.insert(0, str(HERE))
    import diag_core as D
    from d2_d3_trace import wcsv
    dem, tram = D.eval_files(dens, seed)
    row, dec, sec, _, greens = D.run(spec, dem, tram, seed, trace=True, ctrl_seed=7)
    wcsv(TR / f"trace_{tag}_sec.csv", sec)
    wcsv(TR / f"trace_{tag}_greens.csv", [{k: g.get(k, "") for k in ("phase", "start", "dur", "end", "truncated")}
                                          for g in greens])
    print(json.dumps({k: row[k] for k in KEYS}, default=str))


def main():
    if sys.argv[1] == "--child":
        return child(*sys.argv[2:4], int(sys.argv[4]), sys.argv[5])
    out, dens, seed, pols = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4:]
    TR.mkdir(parents=True, exist_ok=True)

    def one(p):
        tag = f"{p.replace(':', '-')}_{dens}_{seed}"
        r = subprocess.run([sys.executable, __file__, "--child", p, dens, str(seed), tag],
                           capture_output=True, text=True)
        line = [l for l in r.stdout.splitlines() if l.startswith("{")]
        if r.returncode or not line:
            return {"policy": p, "error": r.stderr[-500:]}
        return {"policy": p, "density": dens, "seed": seed, **json.loads(line[-1])}

    with ThreadPoolExecutor(MAX_WORKERS) as ex:
        rows = list(ex.map(one, pols))
    new = not out.exists()
    keys = ["policy", "density", "seed"] + KEYS
    with open(out, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys + ["error"], extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()

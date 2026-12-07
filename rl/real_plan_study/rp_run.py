"""
rp_run.py — run ONE episode of the real-plan study for a controller spec and write its outputs.

Outputs in <out_dir>/: <tag>.csv (one metrics row), <tag>_greens.csv (every green interval),
and <tag>.done — the completion marker, written LAST and only after both files are complete
(atomic renames), so a batch can resume safely.

Seeds: this module refuses the evaluation block 10001-10020 unless --allow-eval-seeds is given
(Phase A must not touch them).

--design v2 (PREREGISTRATION Amendment 4): max-red enforced for the RL specs ("rl",
"rl_random") only; for every baseline it runs in shadow mode (counted, never applied), so their
dynamics and v1 output fields are unchanged. Default --design v1 = Phase B v1, unchanged.

CLI:  python rp_run.py --ctrl replica:3:40 --scenario main --density 2x --seed 101 \
          --window 0809 --out-dir <dir> [--guard]
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rp_config as C                                  # noqa: E402
import rp_demand                                       # noqa: E402
from rp_controllers import build                       # noqa: E402
from rp_detectors import ParityGuard                   # noqa: E402
from rp_episode import RPEpisode                       # noqa: E402

EVAL_SEEDS = set(range(10001, 10021))


def tag_of(ctrl, scenario, density, seed, window):
    return f"{ctrl.replace(':', '-')}_{scenario}_{density}_{seed}_{window}"


RL_SPECS = ("rl", "rl_random")


def run_one(ctrl_spec, scenario, density, seed, window, guard=False, model=None, rl_seed=0,
            allow_eval_seeds=False, design="v1"):
    if seed in EVAL_SEEDS and not allow_eval_seeds:
        raise RuntimeError(f"seed {seed} is an evaluation seed (10001-10020); refused")
    demand = rp_demand.demand_file(scenario, density, seed)
    ctrl = build(ctrl_spec, seed=rl_seed, model=model)
    ctrl.reset()
    ep = RPEpisode(scenario, [demand, str(C.TRAM_FILES[window])], sumo_seed=seed,
                   loop_distances=ctrl.loop_distances, demand_file=demand, design=design,
                   maxred_enforce=(design == "v2" and ctrl_spec in RL_SPECS))
    ep.start()
    pg = ParityGuard() if guard else None
    while ep.advance():
        m = ep.sched.mask()
        st = ep.sched.state()
        if pg is not None:
            with pg:
                a = ctrl.decide(m, st, ep.det)
        else:
            a = ctrl.decide(m, st, ep.det)
        ep.sched.apply(int(a), ep.t)
    row = ep.finish()
    row = {"controller": ctrl_spec, "scenario": scenario, "density": density, "seed": seed,
           "window": window, **row}
    if pg is not None:
        row["parity_checked_calls"] = pg.checked_calls
        row["parity_violations"] = len(pg.violations)
    return row, ep.sched.greens, ep.sched.force_events, ep.sched.pt_starts


def _atomic_csv(path: Path, rows, fields):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    with os.fdopen(fd, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def write_outputs(out_dir: Path, tag: str, row, greens):
    out_dir.mkdir(parents=True, exist_ok=True)
    _atomic_csv(out_dir / f"{tag}.csv", [row], list(row.keys()))
    g = [{"phase": x["phase"], "start": x["start"], "dur": x["dur"], "end": x["end"],
          "truncated": int(bool(x.get("truncated")))} for x in greens]
    _atomic_csv(out_dir / f"{tag}_greens.csv", g, ["phase", "start", "dur", "end", "truncated"])
    marker = out_dir / f"{tag}.done"
    fd, tmp = tempfile.mkstemp(dir=str(out_dir), suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        f.write("complete\n")
    os.replace(tmp, marker)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctrl", required=True)
    ap.add_argument("--scenario", required=True, choices=list(C.SCENARIOS))
    ap.add_argument("--density", required=True, choices=list(C.LEVELNUM))
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--window", required=True, choices=list(C.TRAM_FILES))
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--guard", action="store_true")
    ap.add_argument("--rl-seed", type=int, default=0)
    ap.add_argument("--design", choices=C.DESIGNS, default="v1")
    a = ap.parse_args()
    tag = tag_of(a.ctrl, a.scenario, a.density, a.seed, a.window)
    out = Path(a.out_dir)
    if (out / f"{tag}.done").exists():
        print(f"skip {tag}")
        return
    row, greens, _, _ = run_one(a.ctrl, a.scenario, a.density, a.seed, a.window,
                                guard=a.guard, rl_seed=a.rl_seed, design=a.design)
    write_outputs(out, tag, row, greens)
    print(f"[{tag}] arr={row['n_arrived_cars']}/{row['n_scheduled_cars']} e3={row['car_e3']} "
          f"tram={row['tram_delay']} grid={row['gridlock']} force={row['force_firings']} "
          f"viol={row['viol_conflict']}/{row['viol_g_to_r']}/{row['viol_r_to_y']} "
          f"coll={row['coll_normal']}/{row['coll_internal']}")


if __name__ == "__main__":
    main()

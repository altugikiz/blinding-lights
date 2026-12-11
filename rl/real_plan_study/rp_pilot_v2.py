"""
rp_pilot_v2.py — Mac pilot of design v2 (PREREGISTRATION Amendment 4 K): PILOT — pipeline check,
not a study result. Never pooled with Kaggle results; no design parameter may change because of it
(Amendment 4 G).

Evaluates the pilot model (eps v2, seed 4101, 50 000 steps, Mac) and, for comparison, the v1
eps_4101 checkpoint at 50 000 steps (Kaggle-trained, from branch kaggle-runs) on validation seed 101,
window 0809, main scenario, 1x/2x/3x (v2 model under the v2 RL mask, v1 model under v1), and
summarises the training-episode gridlock rate per 10 000-step block of both runs.

Usage: python rp_pilot_v2.py <v2_model.zip> <v2_train_log.csv> <v1_ck50000.zip> <v1_train_log.csv> <out_dir>
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

KEYS = ("car_e3", "tram_delay", "gridlock", "n_arrived_cars", "n_scheduled_cars", "force_firings",
        "maxred_firings", "maxred_firings_P1", "maxred_firings_P2", "maxred_firings_P3",
        "maxred_firings_P4", "pt_valid_unforced", "pt_chosen_unforced", "backlog_end",
        "coll_normal", "coll_internal", "teleports")


def child(model, design, density, out):
    import torch as th
    th.set_num_threads(1)
    import rp_health as H
    from rp_masked_dqn import RPMaskedDQN
    m = RPMaskedDQN.load(model, device="cpu")
    r = H.rl_episode(m, density, 101, "0809", design=design)
    json.dump(r, open(out, "w"), default=str)


def blocks(log, upto=50_000, size=10_000):
    rows = [r for r in csv.DictReader(open(log)) if int(r["num_timesteps"]) <= upto]
    out = []
    for b in range(0, upto, size):
        rs = [r for r in rows if b < int(r["num_timesteps"]) <= b + size]
        out.append({"steps": f"{b + 1}-{b + size}", "episodes": len(rs),
                    "gridlocked": sum(int(r["gridlock"]) for r in rs),
                    "rate": round(sum(int(r["gridlock"]) for r in rs) / max(1, len(rs)), 3)})
    return out


def main():
    if sys.argv[1] == "--child":
        return child(*sys.argv[2:6])
    v2m, v2log, v1m, v1log, out = sys.argv[1:6]
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    jobs = [(name, m, d, dens) for name, m, d in (("v2_pilot", v2m, "v2"), ("v1_eps_4101_ck50000", v1m, "v1"))
            for dens in ("1x", "2x", "3x")]

    def one(j):
        name, m, d, dens = j
        f = out / f"{name}_{dens}.json"
        subprocess.run([sys.executable, __file__, "--child", m, d, dens, str(f)], capture_output=True,
                       cwd=str(HERE))
        r = json.load(open(f))
        return {"model": name, "design": d, "density": dens, **{k: r.get(k) for k in KEYS},
                **{f"exec_{p}": r.get(f"exec_a{i}") for i, p in enumerate(("P1", "P2", "P3", "P4", "PT"))}}
    with ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(one, jobs))
    with open(out / "pilot_eval.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    gl = {"v2_pilot": blocks(v2log), "v1_eps_4101": blocks(v1log)}
    json.dump(gl, open(out / "pilot_training_gridlock.json", "w"), indent=1)
    for r in rows:
        print(r)
    print(json.dumps(gl, indent=1))


if __name__ == "__main__":
    main()

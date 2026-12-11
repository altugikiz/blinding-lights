"""
make_v3_reference.py — Mac reference values for the v3 Kaggle gates (PREREGISTRATION Amendment 5).
EXPLORATORY. Validation seed 101 only.

Writes rl/cloud/reference/v3/gate_episodes_mac.csv: the 4 gate episodes of make_jobs_v3.GATE, run
with v3_episode (the code the Kaggle runner executes). Simulation and greedy inference are
byte-identical between the Mac and Kaggle (platform check; DIAGNOSIS D2; Phase C gate), so these rows
are a valid cross-platform reference. Before writing, the two v2-path rows must equal the Kaggle
health CSV @831acc1 field by field (otherwise the script stops), which re-checks that claim.

The training smoke reference (mac_smoke_v3.json) is written by `v3_tests.py e` (test (e)).

Usage: rl/venv/bin/python rl/real_plan_study/v3/make_v3_reference.py [--work DIR]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_jobs_v3 as MJ                         # noqa: E402
import v3_tests as T                              # noqa: E402  (git_blob, v2_model, run_episodes, as_cell)

OUT = MJ.REPO / MJ.GATE_REF


def gate_specs(model_path_fn, work: str) -> list[dict]:
    specs = []
    for g in MJ.GATE:
        s = {"kind": g["kind"], "mode": g["mode"], "scenario": "main", "density": g["density"], "seed": 101,
             "window": "0809", "work": work, "tag": g["tag"]}
        if g["kind"] == "rl":
            s["model"] = str(model_path_fn(g["model"]))
        else:
            s["ctrl"] = g["ctrl"]
        specs.append(s)
    return specs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=os.environ.get("RP_V3_SCRATCH", "/tmp/rp_v3_tests"))
    a = ap.parse_args()
    T.SCR = Path(a.work)
    specs = gate_specs(T.v2_model, str(Path(a.work) / "work"))
    res = T.run_episodes(specs)
    hp = T.git_blob(f"{MJ.HEALTH['health_commit']}:{MJ.HEALTH['health_csv']}", Path(a.work) / "health.csv")
    assert T.V.PE.file_sha256(hp) == MJ.HEALTH["health_csv_sha256"]
    health = {r["tag"]: r for r in csv.DictReader(open(hp))}
    rows = []
    for g, s, r in zip(MJ.GATE, specs, res):
        row = {"tag": g["tag"], "kind": g["kind"], "mode": g["mode"], "density": g["density"], "seed": 101,
               "window": "0809", **{k: T.as_cell(v) for k, v in r["row"].items()}}
        if g["health_tag"]:
            ref = health[g["health_tag"]]
            # a column absent from the row (e.g. RL-only columns of a baseline) is "" in the CSV
            diffs = {c: [ref[c], row.get(c, "")] for c in ref if c not in T.IDENT and ref[c] != row.get(c, "")}
            if diffs:
                sys.exit(f"{g['tag']}: differs from Kaggle health CSV @831acc1: {diffs}")
            print(f"{g['tag']}: equal to Kaggle health row {g['health_tag']} "
                  f"({sum(1 for c in ref if c not in T.IDENT)} fields)")
        rows.append(row)
        print(f"{g['tag']}: car {row['car_e3']} tram {row['tram_delay']} gridlock {row['gridlock']} "
              f"fx_starts {row.get('fx_starts', '-')}")
    fields = list(dict.fromkeys(k for r in rows for k in r))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT.relative_to(MJ.REPO)} ({len(rows)} rows, {len(fields)} columns)")


if __name__ == "__main__":
    main()

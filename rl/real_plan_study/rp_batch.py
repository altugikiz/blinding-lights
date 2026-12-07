"""
rp_batch.py — resumable parallel batch of rp_run.py episodes (Phase A power/thermal policy).

* At most MAX_WORKERS parallel processes (environment variable, default 4).
* Run the whole batch under `caffeinate -dimsu python rp_batch.py ...`.
* If --expect-minutes > 10: require "AC Power" in `pmset -g batt` before starting; otherwise
  write a note to <out>/POWER_WAIT.log and re-check every 5 min for up to 30 min, then exit 3.
* A run is complete iff <tag>.done exists (rp_run writes it last). On start, any output of a
  run WITHOUT its marker is moved (never deleted) to <out>/quarantine/<timestamp>/ and re-run.
* Child PIDs are appended to <out>/pids.txt; completion is checked by counting markers.

Jobs file: JSON list of {"ctrl","scenario","density","seed","window"[,"guard"][,"design"]}.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rp_demand                         # noqa: E402
from rp_run import tag_of                # noqa: E402


def on_ac() -> bool:
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
    return "AC Power" in out


def wait_for_ac(out: Path) -> bool:
    log = out / "POWER_WAIT.log"
    for i in range(7):                   # now, then every 5 min for 30 min
        if on_ac():
            return True
        with open(log, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} not on AC power; waiting (check {i + 1}/7)\n")
        if i < 6:
            time.sleep(300)
    return False


def quarantine(out: Path, tags):
    q = None
    for t in tags:
        if (out / f"{t}.done").exists():
            continue
        for f in (out / f"{t}.csv", out / f"{t}_greens.csv"):
            if f.exists():
                if q is None:
                    q = out / "quarantine" / time.strftime("%Y%m%d_%H%M%S")
                    q.mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), str(q / f.name))
    for f in out.glob("*.tmp"):
        if q is None:
            q = out / "quarantine" / time.strftime("%Y%m%d_%H%M%S")
            q.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), str(q / f.name))
    return q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--expect-minutes", type=float, default=0.0)
    a = ap.parse_args()
    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    jobs = json.load(open(a.jobs))
    workers = int(os.environ.get("MAX_WORKERS", "4"))
    assert 1 <= workers <= 4, "MAX_WORKERS must be 1..4 on this machine"
    if a.expect_minutes > 10 and not wait_for_ac(out):
        print("not on AC power after 30 min; stopping", flush=True)
        sys.exit(3)
    tags = [tag_of(j["ctrl"], j["scenario"], j["density"], j["seed"], j["window"]) for j in jobs]
    q = quarantine(out, tags)
    if q:
        print(f"quarantined incomplete outputs -> {q}", flush=True)
    # demand files are generated sequentially before any parallel run (no write races)
    for j in jobs:
        rp_demand.demand_file(j["scenario"], j["density"], j["seed"])
    todo = [(j, t) for j, t in zip(jobs, tags) if not (out / f"{t}.done").exists()]
    print(f"jobs={len(jobs)} todo={len(todo)} workers={workers}", flush=True)
    (out / "logs").mkdir(exist_ok=True)

    def run(jt):
        j, t = jt
        cmd = [sys.executable, str(HERE / "rp_run.py"), "--ctrl", j["ctrl"], "--scenario", j["scenario"],
               "--density", j["density"], "--seed", str(j["seed"]), "--window", j["window"],
               "--out-dir", str(out)] + (["--guard"] if j.get("guard") else []) \
            + (["--design", j["design"]] if j.get("design") else [])
        with open(out / "logs" / f"{t}.log", "w") as lg:
            p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(HERE))
            with open(out / "pids.txt", "a") as f:
                f.write(f"{p.pid} {t}\n")
            return p.wait()

    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex:
        rcs = list(ex.map(run, todo))
    done = sum(1 for t in tags if (out / f"{t}.done").exists())
    print(f"finished in {time.time() - t0:.0f}s nonzero_rc={sum(1 for r in rcs if r)} "
          f"complete={done}/{len(tags)}", flush=True)
    sys.exit(0 if done == len(tags) else 1)


if __name__ == "__main__":
    main()

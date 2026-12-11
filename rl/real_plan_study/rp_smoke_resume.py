"""
rp_smoke_resume.py — Phase A smoke test of checkpoint/resume (NOT FOR ANALYSIS).

1. Start rp_train.py (seed, steps) into <out>/run_B.
2. When train_log.csv has >= --kill-after-episodes rows (completion checked by output count,
   never by process-name polling), wait --extra-s seconds (so the kill lands mid-episode) and
   SIGKILL the training process.
3. Re-run the identical command (it resumes from resume/) until DONE.
4. Compare run_B with the uninterrupted <out>/run_A: q-network and target-network parameters
   of final.zip, every checkpoint, and train_log.csv (all columns except wall_s).
Writes <out>/resume_check.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import signal
import subprocess
import sys
import time
import zipfile
import io
from pathlib import Path

import torch as th

HERE = Path(__file__).resolve().parent


def n_rows(log: Path) -> int:
    if not log.exists():
        return 0
    return max(0, sum(1 for _ in open(log)) - 1)


def params(zpath: Path):
    with zipfile.ZipFile(zpath) as z:
        return th.load(io.BytesIO(z.read("policy.pth")), map_location="cpu")


def same_params(a: Path, b: Path) -> bool:
    pa, pb = params(a), params(b)
    return pa.keys() == pb.keys() and all(th.equal(pa[k], pb[k]) for k in pa)


def log_rows(p: Path):
    return [{k: v for k, v in r.items() if k != "wall_s"} for r in csv.DictReader(open(p))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=4101)
    ap.add_argument("--steps", type=int, default=10000)
    ap.add_argument("--ckpt-interval", type=int, default=2500)
    ap.add_argument("--kill-after-episodes", type=int, default=12)
    ap.add_argument("--extra-s", type=float, default=3.0)
    a = ap.parse_args()
    out = Path(a.out)
    rb = out / "run_B"
    cmd = [sys.executable, str(HERE / "rp_train.py"), "--seed", str(a.seed), "--steps", str(a.steps),
           "--ckpt-interval", str(a.ckpt_interval), "--out-dir", str(rb)]
    rb.mkdir(parents=True, exist_ok=True)
    with open(out / "run_B_part1.log", "w") as lg:
        p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT)
    (out / "run_B_pid.txt").write_text(f"{p.pid}\n")
    while n_rows(rb / "train_log.csv") < a.kill_after_episodes and p.poll() is None:
        time.sleep(1.0)
    time.sleep(a.extra_s)
    killed_at = {"episodes_logged": n_rows(rb / "train_log.csv"),
                 "checkpoints": sorted(f.name for f in rb.glob("ck_*_steps.zip"))}
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    t0 = time.time()
    with open(out / "run_B_part2.log", "w") as lg:
        r = subprocess.run(cmd, stdout=lg, stderr=subprocess.STDOUT)
    resume_line = [l for l in open(out / "run_B_part2.log") if l.startswith("resume")]
    ra = out / "run_A"
    cks = sorted(f.name for f in ra.glob("ck_*_steps.zip"))
    res = {
        "killed_at": killed_at, "resume_rc": r.returncode,
        "resume_line": resume_line[0].strip() if resume_line else None,
        "resume_wall_s": round(time.time() - t0, 1),
        "final_params_identical": same_params(ra / "final.zip", rb / "final.zip"),
        "checkpoints_identical": {c: (rb / c).exists() and same_params(ra / c, rb / c) for c in cks},
        "train_log_identical_except_wall": log_rows(ra / "train_log.csv") == log_rows(rb / "train_log.csv"),
        "train_log_rows": [n_rows(ra / "train_log.csv"), n_rows(rb / "train_log.csv")],
    }
    json.dump(res, open(out / "resume_check.json", "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()

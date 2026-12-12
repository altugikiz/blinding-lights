"""
make_reference.py — write the small exact Mac references used by platform_check.py.

Run once on the reference platform (Mac, rl/venv, Eclipse SUMO 1.27.1) from anywhere:
    python rl/cloud/make_reference.py

Writes rl/cloud/reference/:
  golden_full.json     every scalar field of the golden episode (evaluation.run_episode,
                       actuated_y3s, 1x, seed 42, 08:00-09:00)
  smoke_reference.json sha256 of the policy parameters (q_net + q_net_target state dict) of the
                       Phase A smoke run run_A (seed 4101, 10 000 steps, checkpoints every 2 500):
                       ck_2500/5000/7500/10000 and final.zip. The run_A model files are local-only
                       (not committed); the script refuses to write the reference unless run_A's
                       train_log.csv equals the committed one. The same hashes are also computed
                       for every other local copy of the smoke run (run_B, par4_copy1..4) and
                       recorded as a cross-check.
  smoke_params.npz     the same parameters as float32 arrays (to measure the size of a drift)
  train_log.csv        copy of the committed run_A train_log.csv
  MANIFEST.json        paths + sha256 of the committed comparison material (verification and
                       selection episodes, frozen_baselines.yaml) and of every reference file

Functions are imported by platform_check.py (params_sha256, params_arrays, golden_full).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

RL = Path(__file__).resolve().parents[1]
REPO = RL.parent
REF = Path(__file__).resolve().parent / "reference"
STUDY = RL / "results" / "real_plan_study"
SMOKE_FILES = ["ck_2500_steps.zip", "ck_5000_steps.zip", "ck_7500_steps.zip",
               "ck_10000_steps.zip", "final.zip"]


def _state_dict(zpath):
    import torch as th
    with zipfile.ZipFile(zpath) as z:
        return th.load(io.BytesIO(z.read("policy.pth")), map_location="cpu")


def params_sha256(zpath) -> str:
    """sha256 over (name, dtype, shape, raw bytes) of every tensor of the SB3 policy state dict.
    The zip file itself is not hashed: it also stores platform info (system_info.txt)."""
    sd = _state_dict(zpath)
    h = hashlib.sha256()
    for k in sorted(sd):
        t = sd[k].contiguous()
        h.update(k.encode()); h.update(str(t.dtype).encode()); h.update(str(tuple(t.shape)).encode())
        h.update(t.numpy().tobytes())
    return h.hexdigest()


def params_arrays(zpath) -> dict:
    return {k: v.contiguous().numpy() for k, v in _state_dict(zpath).items()}


def golden_full() -> dict:
    """Run the golden episode and return all scalar fields (cwd must not matter)."""
    cwd = os.getcwd()
    os.chdir(RL)
    sys.path.insert(0, str(RL))
    try:
        import evaluation as E
        tram = E.generate_tram_routes("08:00", "09:00")
        g = E.GOLDEN
        r = E.run_episode(g["controller"], g["density"], g["seed"], tram)
        os.unlink(tram)
    finally:
        os.chdir(cwd)
    return {k: v for k, v in r.items() if isinstance(v, (int, float, str, bool, type(None)))}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def smoke_hashes(run_dir: Path) -> dict:
    return {f: params_sha256(run_dir / f) for f in SMOKE_FILES}


def comparison_material() -> dict:
    """Committed per-episode outputs the platform check compares against (paths relative to repo)."""
    out = {}
    for key, d, jobs in (("verify", STUDY / "verify" / "batch_w4", STUDY / "verify" / "jobs.json"),
                         ("selection", STUDY / "tuning" / "selection", STUDY / "tuning" / "jobs_selection.json")):
        files = sorted(p for p in d.iterdir() if p.suffix == ".csv")
        out[key] = {"dir": str(d.relative_to(REPO)), "jobs": str(jobs.relative_to(REPO)),
                    "n_jobs": len(json.load(open(jobs))),
                    "n_metric_csv": sum(1 for p in files if not p.name.endswith("_greens.csv")),
                    "n_greens_csv": sum(1 for p in files if p.name.endswith("_greens.csv")),
                    "sha256": {p.name: sha256_file(p) for p in files}}
    fb = STUDY / "frozen_baselines.yaml"
    out["frozen_baselines"] = {"path": str(fb.relative_to(REPO)), "sha256": sha256_file(fb)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden-out", help="only run the golden episode and write its fields here")
    a = ap.parse_args()
    if a.golden_out:
        json.dump(golden_full(), open(a.golden_out, "w"), indent=1, sort_keys=True)
        return
    import numpy as np
    REF.mkdir(exist_ok=True)
    g = golden_full()
    json.dump(g, open(REF / "golden_full.json", "w", newline="\n"), indent=1, sort_keys=True)

    smoke = STUDY / "smoke"
    run_a = smoke / "run_A"
    committed_log = run_a / "train_log.csv"
    # the local run_A must be the run whose log is committed (git shows no change to the file)
    import subprocess
    rc = subprocess.run(["git", "-C", str(REPO), "diff", "--quiet", "HEAD", "--", str(committed_log)]).returncode
    if rc != 0 or not all((run_a / f).exists() for f in SMOKE_FILES) or not (run_a / "DONE").exists():
        sys.exit("run_A model files missing or its train_log.csv differs from the committed file: "
                 "re-create run_A in a scratch directory first")
    ref = smoke_hashes(run_a)
    cross = {}
    for d in sorted(smoke.iterdir()):
        if d.is_dir() and d.name != "run_A" and all((d / f).exists() for f in SMOKE_FILES):
            h = smoke_hashes(d)
            cross[d.name] = {"all_equal_to_run_A": h == ref}
    json.dump({"command": "cd rl/real_plan_study && python rp_train.py --seed 4101 --steps 10000 "
                          "--ckpt-interval 2500 --out-dir ../results/real_plan_study/smoke/run_A",
               "source_dir": str(run_a.relative_to(REPO)),
               "hash_definition": "make_reference.params_sha256 (policy.pth state dict: name, dtype, shape, bytes)",
               "policy_params_sha256": ref,
               "local_copies_cross_check": cross},
              open(REF / "smoke_reference.json", "w", newline="\n"), indent=1)
    arrays = {}
    for f in SMOKE_FILES:
        for k, v in params_arrays(run_a / f).items():
            arrays[f"{f}::{k}"] = v
    np.savez_compressed(REF / "smoke_params.npz", **arrays)
    shutil.copyfile(committed_log, REF / "train_log.csv")
    old = REF / "smoke_ck2500.json"          # superseded by smoke_reference.json
    if old.exists():
        old.unlink()
    man = {"comparison_material": comparison_material(),
           "reference_files": {p.name: sha256_file(p) for p in sorted(REF.iterdir())
                               if p.name != "MANIFEST.json"}}
    json.dump(man, open(REF / "MANIFEST.json", "w", newline="\n"), indent=1)
    print(json.dumps({"golden": [g.get("n_arrived"), g.get("tram_delay_mean"), g.get("e3_mean")],
                      "smoke": ref, "cross": cross}, indent=1))


if __name__ == "__main__":
    main()

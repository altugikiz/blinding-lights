"""
rp_phase_b_tests.py — Phase B pre-flight tests of the training arms (PREREGISTRATION
Amendment 2 b). Training seed 4101 only; outputs are scratch, NOT FOR ANALYSIS.

Tests (one JSON report, --out/phase_b_tests.json):
  shape      SB3 training passes a (1, 31) observation batch to predict (short probe).
  faithful   `--arm faithful` (default) reproduces the Phase A smoke run bit for bit:
             policy-parameter sha256 of ck_2500/5000/7500/10000 + final vs
             rl/cloud/reference/smoke_reference.json, train_log.csv rows (excl. wall_s) vs
             rl/cloud/reference/train_log.csv.
  epsilon    20 000-step eps run with --step-log: logged epsilon per step equals SB3's linear
             schedule; per 1 000-step window, explored count vs the binomial expectation
             sum(eps) with sd sqrt(sum eps(1-eps)), pass iff |z| <= 3; every explored action
             valid under the exact mask.
  determinism eps 10 000 steps: run alone (1 worker), then 4 concurrent copies (4 workers):
             all hashes, train_log (excl. wall_s), action_log and step_log identical.
  resume     eps run_B SIGKILLed mid-episode after --kill-after-episodes episodes, re-run to
             completion; equal to the uninterrupted eps run_A in hashes and all logs (incl.
             the per-step epsilon and exploration draws).

Parallelism never exceeds 4 processes. Completion is checked by DONE files / output counts,
never by process-name polling.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RL = HERE.parent
sys.path.insert(0, str(RL / "cloud"))
import make_reference as MR                     # noqa: E402

CKS = ["ck_2500_steps.zip", "ck_5000_steps.zip", "ck_7500_steps.zip", "ck_10000_steps.zip",
       "final.zip"]


def train_cmd(out: Path, arm: str, steps: int, ckpt: int = 2500, step_log: bool = True):
    c = [sys.executable, str(HERE / "rp_train.py"), "--seed", "4101", "--steps", str(steps),
         "--ckpt-interval", str(ckpt), "--out-dir", str(out), "--arm", arm]
    return c + (["--step-log"] if step_log else [])


def start(cmd, log: Path, pids: Path):
    lg = open(log, "a")
    p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(HERE))
    with open(pids, "a") as f:
        f.write(f"{p.pid} {log.name}\n")
    return p, lg


def wait_all(procs):
    rcs = []
    for p, lg in procs:
        rcs.append(p.wait()); lg.close()
    return rcs


def rows(p: Path, drop=("wall_s",)):
    if not p.exists():
        return None
    return [{k: v for k, v in r.items() if k not in drop} for r in csv.DictReader(open(p))]


def hashes(d: Path, names=CKS):
    return {n: (MR.params_sha256(d / n) if (d / n).exists() else None) for n in names}


def compare_runs(a: Path, b: Path, names=CKS) -> dict:
    ha, hb = hashes(a, names), hashes(b, names)
    out = {"hashes_equal": all(ha[n] is not None and ha[n] == hb[n] for n in names)}
    for lg in ("train_log.csv", "action_log.csv", "step_log.csv"):
        ra, rb = rows(a / lg), rows(b / lg)
        out[lg] = (ra == rb) if ra is not None else "absent"
        out[f"{lg}_rows"] = [len(ra) if ra else 0, len(rb) if rb else 0]
    out["identical"] = out["hashes_equal"] and all(out[l] is True for l in
                                                   ("train_log.csv", "action_log.csv")) \
        and out["step_log.csv"] in (True, "absent")
    return out


def schedule_eps(t_prev: int, total: int, frac=0.1, e0=1.0, e1=0.05) -> float:
    """SB3 LinearSchedule value after t_prev completed steps of a `total`-step run."""
    prog = t_prev / total
    return e1 if prog > frac else e0 + prog * (e1 - e0) / frac


def epsilon_test(run: Path, total: int) -> dict:
    st = list(csv.DictReader(open(run / "step_log.csv")))
    wins, max_dev, n_explored, n_bad, n_greedy_invalid = {}, 0.0, 0, 0, 0
    for r in st:
        t = int(r["t"])
        if r["warmup"] == "1":
            continue
        eps = float(r["eps"])
        max_dev = max(max_dev, abs(eps - schedule_eps(t - 1, total)))
        w = wins.setdefault((t - 1) // 1000, {"n": 0, "obs": 0, "exp": 0.0, "var": 0.0})
        w["n"] += 1
        w["obs"] += int(r["explored"])
        w["exp"] += eps
        w["var"] += eps * (1 - eps)
        if r["explored"] == "1":
            n_explored += 1
            n_bad += r["valid"] == "0"
        elif r["valid"] == "0":
            n_greedy_invalid += 1
    table = []
    for k in sorted(wins):
        w = wins[k]
        z = (w["obs"] - w["exp"]) / math.sqrt(w["var"]) if w["var"] > 0 else 0.0
        table.append({"window": f"{k * 1000 + 1}-{(k + 1) * 1000}", "n": w["n"],
                      "explored": w["obs"], "expected": round(w["exp"], 2),
                      "sd": round(math.sqrt(w["var"]), 2), "z": round(z, 2), "pass": abs(z) <= 3})
    warm = sum(1 for r in st if r["warmup"] == "1")
    return {"steps_logged": len(st), "warmup_steps": warm,
            "eps_max_abs_dev_from_schedule": max_dev, "explored_total": n_explored,
            "explored_invalid": n_bad, "greedy_invalid_after_warmup": n_greedy_invalid,
            "windows": table, "all_windows_pass": all(w["pass"] for w in table),
            "pass": all(w["pass"] for w in table) and n_bad == 0 and max_dev < 1e-12
            and warm == 1000}


SHAPE_PROBE = r"""
import sys, json
sys.path.insert(0, sys.argv[1])
import torch as th, rp_train as T
from rp_env import RPEnv
from rp_masked_dqn import RPMaskedDQN
seen = []
orig = RPMaskedDQN.predict
def wrapped(self, observation, *a, **k):
    import numpy as np
    seen.append(list(np.asarray(observation).shape))
    return orig(self, observation, *a, **k)
RPMaskedDQN.predict = wrapped
th.set_num_threads(1)
env = RPEnv(sigma=12.4186, train=True, seed=4101)
m = RPMaskedDQN("MlpPolicy", env, seed=4101, verbose=0, **T.HYPER)
m.mask_fn = env.action_masks
m.learn(total_timesteps=1010)
env.close()
print(json.dumps({"predict_calls": len(seen), "shapes": sorted({tuple(s) for s in seen})}))
"""


def resume_case(out: Path, arm: str, kill_after: int, ref: Path, tag: str) -> dict:
    """SIGKILL a 10 000-step run of `arm` mid-episode after `kill_after` logged episodes, re-run
    it to completion and compare with the uninterrupted run `ref`."""
    rb = out / f"resume_{tag}"
    pids = out / "pids.txt"
    p, lg = start(train_cmd(rb, arm, 10_000), out / f"resume_{tag}_part1.log", pids)
    tl = rb / "train_log.csv"
    while (sum(1 for _ in open(tl)) - 1 if tl.exists() else 0) < kill_after and p.poll() is None:
        time.sleep(0.5)
    time.sleep(3.0)
    killed = {"episodes_logged": sum(1 for _ in open(tl)) - 1, "rc_before_kill": p.poll()}
    os.kill(p.pid, signal.SIGKILL)
    p.wait(); lg.close()
    wait_all([start(train_cmd(rb, arm, 10_000), out / f"resume_{tag}_part2.log", pids)])
    rl = [l.strip() for l in open(out / f"resume_{tag}_part2.log") if l.startswith("resume")]
    ts = int(rl[0].split("num_timesteps=")[1].split()[0]) if rl else None
    r = {"arm": arm, "killed_at": killed, "resume_line": rl[0] if rl else None,
         "resume_timesteps": ts, "resume_mod_train_freq": (ts % 4) if ts is not None else None,
         **compare_runs(ref, rb)}
    r["pass"] = r["identical"] and ts is not None
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--eps-steps", type=int, default=20_000)
    ap.add_argument("--kill-after-episodes", type=int, default=12)
    ap.add_argument("--resume-only", action="store_true",
                    help="after a full run in --out: re-test resume (eps k=0 / faithful k=0 and "
                         "k!=0) in parallel against eps_run_A and faithful_run")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pids = out / "pids.txt"
    if a.resume_only:
        from concurrent.futures import ThreadPoolExecutor
        cases = [("eps", 12, out / "eps_run_A", "eps_k12"),
                 ("faithful", 11, out / "faithful_run", "faithful_k11"),
                 ("faithful", 12, out / "faithful_run", "faithful_k12")]
        for c in cases:
            import shutil
            shutil.rmtree(out / f"resume_{c[3]}", ignore_errors=True)
        with ThreadPoolExecutor(3) as ex:
            rs = list(ex.map(lambda c: resume_case(out, *c), cases))
        res = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "cases": {c[3]: r for c, r in zip(cases, rs)}}
        res["pass"] = all(r["pass"] for r in rs)
        json.dump(res, open(out / "resume_retest.json", "w"), indent=1, default=str)
        print(json.dumps({k: {x: v[x] for x in ("resume_line", "resume_mod_train_freq", "identical")}
                          for k, v in res["cases"].items()}, indent=1), flush=True)
        sys.exit(0 if res["pass"] else 1)
    res = {"started": time.strftime("%Y-%m-%d %H:%M:%S")}

    # shape probe
    r = subprocess.run([sys.executable, "-c", SHAPE_PROBE, str(HERE)], capture_output=True,
                       text=True, cwd=str(HERE))
    line = [l for l in r.stdout.splitlines() if l.startswith("{")]
    res["shape"] = json.loads(line[-1]) if line else {"error": r.stderr[-500:]}
    print("shape", res["shape"], flush=True)

    # 1) eps run_A alone (1 worker)
    ra = out / "eps_run_A"
    t0 = time.time()
    wait_all([start(train_cmd(ra, "eps", 10_000), out / "eps_run_A.log", pids)])
    res["eps_run_A_s"] = round(time.time() - t0, 1)
    print("eps run_A done", flush=True)

    # 2) four concurrent eps copies (4 workers)
    t0 = time.time()
    procs = [start(train_cmd(out / f"eps_par4_copy{i}", "eps", 10_000),
                   out / f"eps_par4_copy{i}.log", pids) for i in range(1, 5)]
    wait_all(procs)
    res["eps_par4_s"] = round(time.time() - t0, 1)
    print("eps par4 done", flush=True)

    # 3) faithful 10k, eps 20k (step log), eps run_B killed + resumed — 3 processes
    fa, e20, rb = out / "faithful_run", out / f"eps_{a.eps_steps}", out / "eps_run_B"
    pf = start(train_cmd(fa, "faithful", 10_000, step_log=False), out / "faithful_run.log", pids)
    pe = start(train_cmd(e20, "eps", a.eps_steps, ckpt=10_000), out / "eps_20k.log", pids)
    pb, lgb = start(train_cmd(rb, "eps", 10_000), out / "eps_run_B_part1.log", pids)
    tl = rb / "train_log.csv"
    while (sum(1 for _ in open(tl)) - 1 if tl.exists() else 0) < a.kill_after_episodes \
            and pb.poll() is None:
        time.sleep(1.0)
    time.sleep(3.0)
    killed = {"episodes_logged": sum(1 for _ in open(tl)) - 1,
              "checkpoints": sorted(f.name for f in rb.glob("ck_*_steps.zip")),
              "rc_before_kill": pb.poll()}
    os.kill(pb.pid, signal.SIGKILL)
    pb.wait(); lgb.close()
    wait_all([start(train_cmd(rb, "eps", 10_000), out / "eps_run_B_part2.log", pids)])
    rl = [l.strip() for l in open(out / "eps_run_B_part2.log") if l.startswith("resume")]
    wait_all([pf, pe])
    print("faithful / eps20k / resume done", flush=True)

    # comparisons
    ref = json.load(open(RL / "cloud" / "reference" / "smoke_reference.json"))["policy_params_sha256"]
    hf = hashes(fa)
    ref_log = rows(RL / "cloud" / "reference" / "train_log.csv")
    new_log = rows(fa / "train_log.csv")
    res["faithful"] = {"hashes": {n: {"ref": ref[n], "new": hf[n], "equal": ref[n] == hf[n]} for n in CKS},
                       "train_log_rows": [len(ref_log), len(new_log or [])],
                       "train_log_identical_excl_wall": ref_log == new_log}
    res["faithful"]["pass"] = all(v["equal"] for v in res["faithful"]["hashes"].values()) \
        and res["faithful"]["train_log_identical_excl_wall"]
    res["epsilon"] = epsilon_test(e20, a.eps_steps)
    res["epsilon"]["train_log_invalid_actions_by_episode"] = [
        (int(r["num_timesteps"]), int(r["invalid_actions"])) for r in rows(e20 / "train_log.csv")
        if int(r["invalid_actions"])]
    det = {f"copy{i}": compare_runs(ra, out / f"eps_par4_copy{i}") for i in range(1, 5)}
    det["copy1_vs_copy2"] = compare_runs(out / "eps_par4_copy1", out / "eps_par4_copy2")
    res["determinism"] = {"runs": det, "pass": all(v["identical"] for v in det.values())}
    res["resume"] = {"killed_at": killed, "resume_line": rl[0] if rl else None,
                     **compare_runs(ra, rb)}
    res["resume"]["pass"] = res["resume"]["identical"] and res["resume"]["resume_line"] is not None
    res["eps_vs_faithful_differ"] = not compare_runs(ra, fa)["hashes_equal"]
    res["all_pass"] = all(res[k]["pass"] for k in ("faithful", "epsilon", "determinism", "resume")) \
        and res["shape"].get("shapes") == [[1, 31]]
    res["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    json.dump(res, open(out / "phase_b_tests.json", "w"), indent=1, default=str)
    print(json.dumps({k: (v.get("pass") if isinstance(v, dict) else v) for k, v in res.items()},
                     indent=1, default=str), flush=True)
    sys.exit(0 if res["all_pass"] else 1)


if __name__ == "__main__":
    main()

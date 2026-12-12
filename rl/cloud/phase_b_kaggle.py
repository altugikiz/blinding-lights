"""
phase_b_kaggle.py — sharded, resumable Phase B runner for Kaggle CPU notebooks (real-plan study,
PREREGISTRATION Amendments 2 and 3). One invocation = one lane session.

Stage "train" (default):
  * Work list: arms {eps, faithful} x seeds 4101-4116 = 32 runs, interleaved
    (4101 eps), (4101 faithful), (4102 eps), ...; each run is the pre-registered protocol:
    rp_train.py, 200 000 steps, checkpoint every 10 000, sigma from sigma.json, training demand
    range of rp_config. --lane k --lanes N assigns the work list round-robin (index % N == k).
  * Skips runs already complete on the push branch (their MANIFEST.json sha256 verified).
  * Determinism gate first: the Phase A smoke command (faithful, seed 4101, 10 000 steps, ckpt
    2 500) twice concurrently; both must be identical to each other (log rows excl. wall_s and
    policy-parameter sha256 of ck_2500/5000/7500/10000 + final) AND to the reference
    (rl/cloud/reference/kaggle_smoke_reference.json; if missing, the first passing gate creates
    it on the push branch). A failing gate stops the lane before any training and pushes the
    gate report.
  * Up to --parallel runs at a time. A run starts only if
    elapsed + expected run time + margin < session cap (12 h). Elapsed counts from $SESSION_T0
    (set it in the first notebook line) or from this process's start. The expected run time is
    measured live (slowest steps/s among running/finished runs; collapse-probe time measured),
    with the platform-check figure (3.52 h per 200 000-step run at 4 parallel) as the prior.
    A hard stop (--hard-stop-min before the cap) kills unfinished runs.
  * A run is atomic per session: completed runs push final.zip, the pre-registered checkpoints,
    train_log.csv, action_log.csv, the invalid-action counts, the collapse probe (D10: one
    fixed 2x main episode, demand/SUMO seed 1 100 005, window 0809, every checkpoint + final),
    wall-clock and MANIFEST.json (sha256 of every pushed file) to
    rl/results/real_plan_study/phase_b/<arm>_<seed>/, one commit per run. Replay buffers and
    resume state are never pushed. An incomplete run is discarded; a later session re-runs it
    from scratch (deterministic).
Stage "health" (Amendment 2 d, diagnostics only): needs all 32 runs complete; 32 x seeds 101/102
  x 1x/2x/3x (window 0809, main) + 18 frozen-baseline episodes; pushes
  phase_b/health/TRAINING_HEALTH.md + data.

Push: a detached git worktree of the push branch; fetch-rebase-retry (5 attempts) so lanes do
not conflict (each run writes only its own directory). Authentication: if $GITHUB_TOKEN is set,
a credential helper reads it from the environment at run time (never printed, logged, written or
stored in .git/config); otherwise (Mac dry runs only) the existing git credentials are used.
Commit author/committer = the repository owner's identity embedded in platform_check.py.

Files: all scratch under --work (default /kaggle/temp/phase_b); /kaggle/working only gets
progress.json + lane.log per lane (--status-dir), far below the ~500-file limit.

--dry-run: --steps/--ckpt-interval/--seeds overrides allowed, --push-branch required and must not
be kaggle-runs, --gate skip allowed, gate reference may be the Mac smoke reference.
Evaluation seeds 10001-10020 are never used here.

--design v2 (PREREGISTRATION Amendment 4 + corrigendum): same work list and protocol with
rp_train.py --design v2 (max-red in the RL mask, v2 observation/reward, deadlock termination OFF);
outputs under rl/results/real_plan_study/phase_b_v2/. Every v2 session (train and health) FIRST
reads the CPU model name (/proc/cpuinfo) and requires "Intel(R) Xeon(R) CPU @ 2.20GHz"; otherwise
it pushes a gate report with the CPU and exits without running anything. The v2 gate then runs the
v2 smoke command (eps arm, seed 4101, 10 000 steps, ckpt 2 500) twice concurrently: both must be
identical to each other and to rl/cloud/reference/kaggle_smoke_reference_v2.json, which the first
passing Intel gate creates on the push branch. v2 collapse (D10 probe and health) = EXECUTED action
share >= 95 % (corrigendum 2); the raw-argmax share is reported. The v2 health stage adds max-red
firings, baseline shadow counts and the training gridlock / backlog record (descriptive).
--dry-run-allow-cpu bypasses the CPU check (recorded) and is refused unless --dry-run is set.
--design v1 (default) is unchanged.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import random
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RL = HERE.parent
REPO = RL.parent
STUDY_CODE = RL / "real_plan_study"
sys.path.insert(0, str(HERE))
import platform_check as PC                      # noqa: E402  (setup_sumo, env_info, identity)

PB_REL = "rl/results/real_plan_study/phase_b"
REF_KAGGLE = HERE / "reference" / "kaggle_smoke_reference.json"
REF_REL = "rl/cloud/reference/kaggle_smoke_reference.json"
ARMS = ("eps", "faithful")
SEEDS = list(range(4101, 4117))
STEPS = 200_000                                   # PREREGISTRATION §4a
CKPT = 10_000                                     # PREREGISTRATION §4a
SMOKE_ARGS = ["--seed", "4101", "--steps", "10000", "--ckpt-interval", "2500"]
SMOKE_FILES = ["ck_2500_steps.zip", "ck_5000_steps.zip", "ck_7500_steps.zip",
               "ck_10000_steps.zip", "final.zip"]
PRIOR_RUN_H = 200_000 / 15.8 / 3600               # platform check eb9096e, 4 parallel: 3.52 h
PRIOR_EP_S = 13.03                                # platform check: s per eval episode, 1 worker
SESSION_H = 12.0
EVAL_SEEDS = set(range(10001, 10021))
HEALTH_SEEDS, HEALTH_DENS, HEALTH_WINDOW = (101, 102), ("1x", "2x", "3x"), "0809"
HEALTH_BASELINES = ("replica:3:20", "mp:headlink", "fixed")   # frozen_baselines.yaml + 4d
# design v2 (Amendment 4)
PB_REL_V2 = "rl/results/real_plan_study/phase_b_v2"
REF_REL_V2 = "rl/cloud/reference/kaggle_smoke_reference_v2.json"
SMOKE_ARGS_V2 = SMOKE_ARGS + ["--design", "v2", "--arm", "eps"]
REQUIRED_CPU = "Intel(R) Xeon(R) CPU @ 2.20GHz"


def pb_rel(a) -> str:
    return PB_REL_V2 if getattr(a, "design", "v1") == "v2" else PB_REL


def read_cpu_model() -> str:
    """CPU model name: /proc/cpuinfo "model name" on Linux (Kaggle); platform_check.cpu_name
    elsewhere (Mac dry runs)."""
    try:
        for ln in open("/proc/cpuinfo"):
            if ln.startswith("model name"):
                return ln.split(":", 1)[1].strip()
    except OSError:
        pass
    return PC.cpu_name()


def cpu_check(a, logf) -> dict:
    cpu = read_cpu_model()
    ok = cpu == REQUIRED_CPU
    r = {"cpu": cpu, "required": REQUIRED_CPU, "match": ok,
         "bypassed": bool(not ok and a.dry_run_allow_cpu)}
    r["pass"] = ok or r["bypassed"]
    log(f"CPU check: '{cpu}' {'OK' if ok else ('BYPASSED (dry run)' if r['bypassed'] else 'REJECTED')}", logf)
    return r


def log(msg: str, f=None):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    if f is not None:
        with open(f, "a") as fh:
            fh.write(line + "\n")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def work_list(seeds) -> list[tuple[str, int]]:
    return [(arm, s) for s in seeds for arm in ARMS]


def lane_runs(runs, k: int, n: int):
    return [r for i, r in enumerate(runs) if i % n == k]


def run_id(arm, seed) -> str:
    return f"{arm}_{seed}"


# ── git (push branch worktree) ──────────────────────────────────────────────────────────────────
class PushRepo:
    def __init__(self, branch: str, wt: Path, logf: Path, dry: bool):
        self.branch, self.wt, self.logf = branch, wt, logf
        tok = bool(os.environ.get("GITHUB_TOKEN"))
        if not tok and not dry:
            sys.exit("GITHUB_TOKEN is not set (required outside --dry-run)")
        # the helper reads the token from the environment at run time; nothing is stored
        helper = '!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f'
        self.g = ["git"] + (["-c", "credential.helper=", "-c", f"credential.helper={helper}"]
                            if tok else [])
        name, mail = PC.DEFAULT_AUTHOR_NAME, PC.DEFAULT_AUTHOR_EMAIL
        self.env = dict(os.environ, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=mail,
                        GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=mail, GIT_TERMINAL_PROMPT="0",
                        LC_ALL="C", LANG="C")

    def git(self, *a, cwd=None, check=True):
        r = subprocess.run(self.g + list(a), cwd=str(cwd or REPO), env=self.env,
                           capture_output=True, text=True)
        if check and r.returncode != 0:
            raise RuntimeError(f"git {a[0]} failed (rc {r.returncode}): {r.stderr.strip()[-300:]}")
        return r

    def fetch(self) -> bool:
        """Fetch the push branch; returns whether it exists on the remote. Retries (shared
        .git between lanes on one machine can hit ref locks)."""
        for i in range(5):
            ls = self.git("ls-remote", "--heads", "origin", f"refs/heads/{self.branch}", check=False)
            if ls.returncode == 0 and not ls.stdout.strip():
                return False
            r = self.git("fetch", "-q", "origin",
                         f"+refs/heads/{self.branch}:refs/remotes/origin/{self.branch}",
                         check=False) if ls.returncode == 0 else ls
            if r.returncode == 0:
                return True
            time.sleep(2 + 3 * random.random())
        raise RuntimeError(f"fetch of {self.branch} failed: {r.stderr.strip()[-300:]}")

    def prepare(self):
        exists = self.fetch()
        self.git("worktree", "remove", "--force", str(self.wt), check=False)
        shutil.rmtree(self.wt, ignore_errors=True)
        self.git("worktree", "prune")
        base = f"origin/{self.branch}" if exists else "HEAD"
        self.git("worktree", "add", "-q", "--detach", str(self.wt), base)
        log(f"push worktree on {base} @ {self.head()[:7]}", self.logf)

    def head(self) -> str:
        return self.git("rev-parse", "HEAD", cwd=self.wt).stdout.strip()

    def sync(self):
        if self.fetch():
            self.git("reset", "-q", "--hard", f"origin/{self.branch}", cwd=self.wt)

    def commit_push(self, paths: list[str], msg: str) -> str:
        """Commit `paths` (relative to the worktree) and push with fetch-rebase-retry."""
        self.git("add", "-f", "--", *paths, cwd=self.wt)
        if self.git("diff", "--cached", "--quiet", cwd=self.wt, check=False).returncode == 0:
            return "nothing to commit"
        self.git("commit", "-q", "-m", msg, cwd=self.wt)
        last = ""
        for attempt in range(1, 6):
            r = self.git("push", "-q", "origin", f"HEAD:refs/heads/{self.branch}", cwd=self.wt,
                         check=False)
            if r.returncode == 0:
                h = self.head()
                log(f"pushed '{msg}' @ {h[:7]} (attempt {attempt})", self.logf)
                return h
            last = r.stderr.strip()[-200:]
            time.sleep(min(30, 2 ** attempt) + 3 * random.random())
            if self.fetch():
                rb = self.git("rebase", "-q", f"origin/{self.branch}", cwd=self.wt, check=False)
                if rb.returncode != 0:
                    self.git("rebase", "--abort", cwd=self.wt, check=False)
                    raise RuntimeError(f"rebase failed: {rb.stderr.strip()[-300:]}")
        raise RuntimeError(f"push failed 5 times: {last}")

    def close(self):
        self.git("worktree", "remove", "--force", str(self.wt), check=False)
        self.git("worktree", "prune", check=False)


def run_complete(wt: Path, rid: str, rel: str = PB_REL) -> tuple[bool, str]:
    d = wt / rel / rid
    mf = d / "MANIFEST.json"
    if not mf.exists():
        return False, "no manifest"
    m = json.load(open(mf))
    if not m.get("complete"):
        return False, "manifest not complete"
    for name, h in m["files"].items():
        p = d / name
        if not p.exists():
            return False, f"missing {name}"
        if sha256(p) != h:
            return False, f"sha256 mismatch {name}"
    return True, f"{len(m['files'])} files verified"


# ── training child: rp_train + collapse probe ───────────────────────────────────────────────────
def collapse_probe(model_path: Path, work: Path, design: str = "v1") -> dict:
    """PREREGISTRATION D10: one fixed 2x main-scenario episode (demand and SUMO seed 1 100 005,
    tram window 0809); v1: collapse iff the unmasked argmax is one action in >= 95 % of decisions;
    v2 (corrigendum 2): episode under the v2 RL mask (max-red enforced), collapse iff one EXECUTED
    action in >= 95 % of decisions (raw share reported)."""
    import numpy as np
    import torch as th
    sys.path.insert(0, str(STUDY_CODE))
    import rp_config as C
    import rp_demand
    from rp_episode import RPEpisode
    from rp_masked_dqn import RPMaskedDQN
    dem = rp_demand.main_file(C.LEVELNUM["2x"], C.COLLAPSE_PROBE_SEED, out_dir=work)
    model = RPMaskedDQN.load(str(model_path), device="cpu")
    ep = RPEpisode("main", [dem, str(C.TRAM_FILES["0809"])], sumo_seed=C.COLLAPSE_PROBE_SEED,
                   demand_file=dem, design=design, maxred_enforce=(design == "v2"))
    ep.start()
    raw, applied = np.zeros(5, int), np.zeros(5, int)
    while ep.advance():
        m = ep.sched.mask()
        st = ep.sched.state()
        obs = ep.det.rl_observation(st["cur"], st["elapsed"])
        with th.no_grad():
            q = model.q_net(th.tensor(obs[None], dtype=th.float32))[0].numpy()
        raw[int(q.argmax())] += 1
        a, _ = model.predict(obs, deterministic=True, action_mask=m)
        applied[int(a)] += 1
        ep.sched.apply(int(a), ep.t)
    row = ep.finish()
    n = int(raw.sum())
    top = float(raw.max() / n) if n else 0.0
    out = {"decisions": n, **{f"raw_a{i}": int(raw[i]) for i in range(5)},
           **{f"applied_a{i}": int(applied[i]) for i in range(5)},
           "raw_top_share": round(top, 4), "collapsed": int(top >= 0.95),
           "car_e3": row.get("car_e3"), "tram_delay": row.get("tram_delay"),
           "gridlock": row.get("gridlock")}
    if design == "v2":
        etop = float(applied.max() / n) if n else 0.0
        out.update(exec_top_share=round(etop, 4), collapsed=int(etop >= 0.95),
                   collapsed_raw=int(top >= 0.95), maxred_firings=row.get("maxred_firings"))
    return out


def do_run(a):
    """Child process: one complete run in --run-dir (train/ + collapse.csv + RUN_COMPLETE)."""
    rd = Path(a.run_dir)
    tr = rd / "train"
    tmp = rd / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMPDIR=str(tmp))
    t0 = time.time()
    cmd = [sys.executable, str(STUDY_CODE / "rp_train.py"), "--seed", str(a.seed),
           "--steps", str(a.steps), "--ckpt-interval", str(a.ckpt_interval), "--out-dir", str(tr),
           "--arm", a.arm, "--design", a.design]
    with open(rd / "train.log", "a") as lg:
        rc = subprocess.run(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(STUDY_CODE),
                            env=env).returncode
    t_train = time.time() - t0
    if rc != 0 or not (tr / "DONE").exists():
        sys.exit(f"training failed rc={rc}")
    import torch as th
    th.set_num_threads(1)
    os.environ["TMPDIR"] = str(tmp)
    t1 = time.time()
    cks = sorted(tr.glob("ck_*_steps.zip"), key=lambda p: int(p.stem.split("_")[1]))
    rows = []
    for p in cks + [tr / "final.zip"]:
        rows.append({"checkpoint": p.name, **collapse_probe(p, tmp, a.design)})
    with open(rd / "collapse.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    t_probe = time.time() - t1
    json.dump({"train_s": round(t_train, 1), "probe_s": round(t_probe, 1),
               "probe_episodes": len(rows)}, open(rd / "RUN_COMPLETE", "w"))
    shutil.rmtree(tmp, ignore_errors=True)


def package_run(rd: Path, dst: Path, meta: dict) -> dict:
    """Copy the pushable files of a finished run into dst and write summary + MANIFEST."""
    tr = rd / "train"
    shutil.rmtree(dst, ignore_errors=True)
    dst.mkdir(parents=True)
    files = sorted(tr.glob("ck_*_steps.zip"), key=lambda p: int(p.stem.split("_")[1]))
    for p in files + [tr / "final.zip", tr / "train_log.csv", tr / "action_log.csv",
                      rd / "collapse.csv"]:
        shutil.copy2(p, dst / p.name)
    with open(rd / "train.log", "rb") as fi, gzip.open(dst / "train_stdout.log.gz", "wb") as fo:
        shutil.copyfileobj(fi, fo)
    tl = list(csv.DictReader(open(tr / "train_log.csv")))
    al = list(csv.DictReader(open(tr / "action_log.csv")))
    col = list(csv.DictReader(open(rd / "collapse.csv")))
    rc = json.load(open(rd / "RUN_COMPLETE"))
    fin = next(r for r in col if r["checkpoint"] == "final.zip")
    summary = {
        **meta,
        "episodes": len(tl), "num_timesteps": int(tl[-1]["num_timesteps"]) if tl else 0,
        "invalid_actions_total": sum(int(r["invalid_actions"]) for r in tl),
        "invalid_actions_after_warmup_episodes": sum(int(r["n_invalid_chosen"]) for r in al
                                                     if int(r["n_warmup"]) == 0),
        "explored_actions_total": sum(int(r["n_explored"]) for r in al),
        "action_counts": {f"a{i}": sum(int(r[f"a{i}"]) for r in al) for i in range(5)},
        "pt_valid_unforced_steps": sum(int(r["n_pt_valid_unforced"]) for r in al),
        "pt_chosen_unforced_steps": sum(int(r["n_pt_chosen_unforced"]) for r in al),
        "force_firings_total": sum(int(r["force_firings"]) for r in tl),
        "gridlock_episodes": sum(int(r["gridlock"]) for r in tl),
        "collapse_final": int(fin["collapsed"]), "collapse_final_top_share": float(fin["raw_top_share"]),
        "collapsed_checkpoints": sum(int(r["collapsed"]) for r in col), "checkpoints_probed": len(col),
        "wall_train_s": rc["train_s"], "wall_probe_s": rc["probe_s"],
        "steps_per_s": round(int(meta["steps"]) / rc["train_s"], 2),
    }
    if meta.get("design") == "v2":
        n = len(tl)
        q = tl[-max(1, n // 4):]
        summary.update(
            design="v2", collapse_rule="executed action share >= 0.95 (Amendment 4 corrigendum 2)",
            collapse_final_exec_top_share=float(fin["exec_top_share"]),
            collapse_final_raw=int(fin["collapsed_raw"]),
            training_gridlock_rate=round(sum(int(r["gridlock"]) for r in tl) / max(1, n), 4),
            training_gridlock_rate_last_quarter=round(sum(int(r["gridlock"]) for r in q) / max(1, len(q)), 4),
            training_backlog_end_mean=round(sum(float(r["backlog_end"] or 0) for r in tl) / max(1, n), 2),
            training_maxred_firings_total=sum(int(r["maxred_firings"] or 0) for r in tl),
            training_terminated_deadlock=sum(int(r["terminated_deadlock"] or 0) for r in tl),
            executed_counts={f"x{i}": sum(int(r[f"x{i}"]) for r in al) for i in range(5)})
    json.dump(summary, open(dst / "summary.json", "w", newline="\n"), indent=1)
    man = {"run": meta["run"], "complete": True, "note": "NOT a replay buffer or resume state; "
           "pushed files only", "files": {p.name: sha256(p) for p in sorted(dst.iterdir())}}
    json.dump(man, open(dst / "MANIFEST.json", "w", newline="\n"), indent=1)
    return summary


# ── determinism gate ────────────────────────────────────────────────────────────────────────────
def load_reference(path: Path) -> dict | None:
    if not path.exists():
        return None
    r = json.load(open(path))
    rows = r.get("train_log_rows")
    if rows is None:                                   # Mac format: train_log.csv beside it
        rows = [{k: v for k, v in x.items() if k != "wall_s"}
                for x in csv.DictReader(open(path.parent / "train_log.csv"))]
    return {"hashes": r["policy_params_sha256"], "rows": rows, "path": str(path)}


def smoke_result(d: Path) -> dict:
    import make_reference as MR
    rows = [{k: v for k, v in x.items() if k != "wall_s"}
            for x in csv.DictReader(open(d / "train_log.csv"))] if (d / "train_log.csv").exists() else []
    return {"hashes": {f: (MR.params_sha256(d / f) if (d / f).exists() else None) for f in SMOKE_FILES},
            "rows": rows}


def first_diff(ra, rb):
    for i, (x, y) in enumerate(zip(ra, rb)):
        if x != y:
            return {"row": i + 1, "fields": {k: [x.get(k), y.get(k)] for k in x if x.get(k) != y.get(k)}}
    return None if len(ra) == len(rb) else {"row": min(len(ra), len(rb)) + 1, "fields": "length"}


def gate(work: Path, ref_path: Path, logf: Path, smoke_args=SMOKE_ARGS) -> dict:
    gd = work / "gate"
    shutil.rmtree(gd, ignore_errors=True)
    gd.mkdir(parents=True)
    procs = []
    t0 = time.time()
    for i in (1, 2):
        (gd / f"tmp{i}").mkdir()
        env = dict(os.environ, TMPDIR=str(gd / f"tmp{i}"))
        lg = open(gd / f"g{i}.log", "w")
        procs.append((subprocess.Popen([sys.executable, str(STUDY_CODE / "rp_train.py")] + list(smoke_args)
                                       + ["--out-dir", str(gd / f"g{i}")], stdout=lg,
                                       stderr=subprocess.STDOUT, cwd=str(STUDY_CODE), env=env), lg))
    rcs = []
    for p, lg in procs:
        rcs.append(p.wait()); lg.close()
    g1, g2 = smoke_result(gd / "g1"), smoke_result(gd / "g2")
    ref = load_reference(ref_path)
    rep = {"rc": rcs, "seconds": round(time.time() - t0, 1),
           "steps_per_s_each": round(10_000 / max(1e-9, time.time() - t0), 1),
           "g1_g2_hashes_equal": g1["hashes"] == g2["hashes"] and None not in g1["hashes"].values(),
           "g1_g2_log_equal": g1["rows"] == g2["rows"] and len(g1["rows"]) > 0,
           "g1_g2_first_diff": first_diff(g1["rows"], g2["rows"]),
           "g1_hashes": g1["hashes"], "g1_log_rows": len(g1["rows"])}
    self_ok = rep["g1_g2_hashes_equal"] and rep["g1_g2_log_equal"] and rcs == [0, 0]
    if ref is None:
        rep["reference"] = "created by this gate" if self_ok else "missing; not created (gate failed)"
        rep["created_reference"] = {"policy_params_sha256": g1["hashes"], "train_log_rows": g1["rows"],
                                    "smoke_args": list(smoke_args),
                                    "source": "first passing Phase B gate"} if self_ok else None
        rep["ref_hashes_equal"] = rep["ref_log_equal"] = self_ok
    else:
        rep["reference"] = ref["path"].replace(str(REPO) + "/", "")
        rep["ref_hashes_equal"] = all(g["hashes"] == ref["hashes"] for g in (g1, g2))
        rep["ref_log_equal"] = all(g["rows"] == ref["rows"] for g in (g1, g2))
        rep["ref_first_diff"] = first_diff(ref["rows"], g1["rows"])
    rep["pass"] = bool(self_ok and rep["ref_hashes_equal"] and rep["ref_log_equal"])
    log(f"gate: {'PASS' if rep['pass'] else 'FAIL'} (g1=g2 hashes {rep['g1_g2_hashes_equal']}, "
        f"logs {rep['g1_g2_log_equal']}; reference hashes {rep['ref_hashes_equal']}, "
        f"logs {rep['ref_log_equal']}; {rep['seconds']} s)", logf)
    return rep


# ── train stage ─────────────────────────────────────────────────────────────────────────────────
class Estimator:
    """Expected wall-clock of one run (training + collapse probe), conservative."""

    def __init__(self, steps: int, n_probe: int, prior_run_h: float | None):
        self.steps = steps
        self.prior_train_s = (prior_run_h if prior_run_h is not None else PRIOR_RUN_H * steps / STEPS) * 3600
        self.prior_probe_s = n_probe * PRIOR_EP_S
        self.rates, self.probe_s = {}, []

    def observe_rate(self, rid, ts, wall_s):
        if ts >= max(1000, 0.02 * self.steps) and wall_s > 0:
            self.rates[rid] = ts / wall_s

    def expected_s(self) -> float:
        tr = self.steps / min(self.rates.values()) if self.rates else self.prior_train_s
        pr = max(self.probe_s) if self.probe_s else self.prior_probe_s
        return tr + pr


def last_row(p: Path):
    try:
        lines = open(p).read().strip().splitlines()
        if len(lines) < 2:
            return None
        return dict(zip(lines[0].split(","), lines[-1].split(",")))
    except OSError:
        return None


def train_stage(a, logf: Path, status: Path, t0: float):
    budget_h = a.budget_h
    elapsed_h = lambda: (time.time() - t0) / 3600       # noqa: E731
    work = Path(a.work)
    rel = pb_rel(a)
    v2 = a.design == "v2"
    repo = PushRepo(a.push_branch, work / "push_wt", logf, a.dry_run)
    repo.prepare()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    if v2:
        # Amendment 4 F/I: the CPU is checked FIRST; a session on another CPU runs nothing
        cc = cpu_check(a, logf)
        if not cc["pass"]:
            gname = f"gate_lane{a.lane}of{a.lanes}_{stamp}.json"
            repo.sync()
            gdir = repo.wt / rel / "gates"
            gdir.mkdir(parents=True, exist_ok=True)
            json.dump({"pass": False, "stage": "cpu", "cpu_check": cc, "lane": a.lane, "lanes": a.lanes,
                       "env": PC.env_info(a._sumo)}, open(gdir / gname, "w"), indent=1, default=str)
            repo.commit_push([f"{rel}/gates/{gname}"],
                             f"phase B v2 gate lane {a.lane}/{a.lanes}: FAIL (CPU {cc['cpu']})")
            repo.close()
            return 2
    seeds = [int(s) for s in a.seeds.split(",")] if a.seeds else SEEDS
    mine = lane_runs(work_list(seeds), a.lane, a.lanes)
    st = {"lane": a.lane, "lanes": a.lanes, "branch": a.push_branch, "assigned": [run_id(*r) for r in mine],
          "already_complete": [], "completed_now": [], "failed": [], "deferred": [], "discarded": [],
          "session_t0": t0, "budget_h": budget_h, "margin_min": a.margin_min, "design": a.design}
    if v2:
        st["cpu_check"] = cc
    pending = []
    for r in mine:
        ok, why = run_complete(repo.wt, run_id(*r), rel)
        (st["already_complete"] if ok else pending).append(run_id(*r) if ok else r)
        log(f"{run_id(*r)}: {'complete (' + why + '), skipped' if ok else 'to run (' + why + ')'}", logf)

    def save_status():
        st["elapsed_h"] = round(elapsed_h(), 3)
        json.dump(st, open(status, "w"), indent=1, default=str)

    def push_status():
        save_status()
        d = repo.wt / rel / "lanes"
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(status, d / f"lane{a.lane}of{a.lanes}_{stamp}.json")
        try:
            repo.sync()
            d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(status, d / f"lane{a.lane}of{a.lanes}_{stamp}.json")
            repo.commit_push([f"{rel}/lanes/lane{a.lane}of{a.lanes}_{stamp}.json"],
                             f"phase B{' v2' if v2 else ''} lane {a.lane}/{a.lanes} status {stamp}")
        except Exception as e:                           # status push is best effort
            log(f"status push failed: {e}", logf)

    save_status()
    if not pending:
        log("nothing to do on this lane", logf)
        push_status(); repo.close(); return 0

    # determinism gate
    if a.gate == "run":
        ref_wt = repo.wt / (REF_REL_V2 if v2 else REF_REL)
        local_ref = HERE / "reference" / ("kaggle_smoke_reference_v2.json" if v2 else "kaggle_smoke_reference.json")
        ref_path = Path(a.gate_reference) if a.gate_reference else (ref_wt if ref_wt.exists() else local_ref)
        rep = gate(work, ref_path, logf, SMOKE_ARGS_V2 if v2 else SMOKE_ARGS)
        rep.update(lane=a.lane, lanes=a.lanes, env=PC.env_info(a._sumo), design=a.design)
        if v2:
            rep["cpu_check"] = cc
        st["gate"] = {k: rep[k] for k in ("pass", "g1_g2_hashes_equal", "g1_g2_log_equal",
                                          "ref_hashes_equal", "ref_log_equal", "reference", "seconds")}
        gname = f"gate_lane{a.lane}of{a.lanes}_{stamp}.json"
        repo.sync()
        gdir = repo.wt / rel / "gates"
        gdir.mkdir(parents=True, exist_ok=True)
        json.dump(rep, open(gdir / gname, "w"), indent=1, default=str)
        paths = [f"{rel}/gates/{gname}"]
        if rep.get("created_reference") and not ref_wt.exists():
            ref_wt.parent.mkdir(parents=True, exist_ok=True)
            cr = dict(rep["created_reference"])
            if v2:
                cr["cpu"] = cc["cpu"]
            json.dump(cr, open(ref_wt, "w", newline="\n"), indent=1)
            paths.append(REF_REL_V2 if v2 else REF_REL)
        repo.commit_push(paths, f"phase B{' v2' if v2 else ''} gate lane {a.lane}/{a.lanes}: "
                                f"{'PASS' if rep['pass'] else 'FAIL'}")
        if not rep["pass"]:
            st["stopped"] = "determinism gate failed; no training"
            push_status(); repo.close(); return 2
    else:
        if not a.dry_run:
            sys.exit("--gate skip is only allowed with --dry-run")
        st["gate"] = "skipped (dry run)"
        log("gate skipped (dry run)", logf)

    n_probe = a.steps // a.ckpt_interval + 1
    est = Estimator(a.steps, n_probe, a.prior_run_h)
    margin_h = a.margin_min / 60
    hard_h = budget_h - a.hard_stop_min / 60
    runs_dir = work / "runs"
    running = {}                                         # rid -> dict
    pids = work / "pids.txt"
    while pending or running:
        # start runs while the budget allows
        while pending and len(running) < a.parallel:
            exp_h = est.expected_s() / 3600
            if elapsed_h() + exp_h + margin_h >= budget_h:
                log(f"budget: elapsed {elapsed_h():.2f} h + expected {exp_h:.2f} h + margin "
                    f"{margin_h:.2f} h >= {budget_h} h; not starting {len(pending)} run(s)", logf)
                st["deferred"] += [run_id(*r) for r in pending]
                pending = []
                break
            arm, seed = pending.pop(0)
            rid = run_id(arm, seed)
            rd = runs_dir / rid
            shutil.rmtree(rd, ignore_errors=True)        # incomplete earlier attempt: from scratch
            rd.mkdir(parents=True)
            cmd = [sys.executable, str(Path(__file__).resolve()), "--do-run", "--arm", arm,
                   "--seed", str(seed), "--run-dir", str(rd), "--steps", str(a.steps),
                   "--ckpt-interval", str(a.ckpt_interval), "--design", a.design]
            lg = open(rd / "child.log", "w")
            p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(HERE),
                                 start_new_session=True)
            with open(pids, "a") as f:
                f.write(f"{p.pid} {rid}\n")
            running[rid] = {"p": p, "lg": lg, "rd": rd, "arm": arm, "seed": seed,
                            "start": time.time(), "start_elapsed_h": round(elapsed_h(), 3)}
            log(f"start {rid} (pid {p.pid}; expected {exp_h:.2f} h)", logf)
        save_status()
        if not running:
            break
        time.sleep(a.poll_s)
        for rid in list(running):
            r = running[rid]
            lr = last_row(r["rd"] / "train" / "train_log.csv")
            if lr:
                est.observe_rate(rid, int(lr["num_timesteps"]), float(lr["wall_s"]))
                st.setdefault("progress", {})[rid] = int(lr["num_timesteps"])
            rc = r["p"].poll()
            if rc is None:
                continue
            r["lg"].close()
            del running[rid]
            if rc == 0 and (r["rd"] / "RUN_COMPLETE").exists():
                rcj = json.load(open(r["rd"] / "RUN_COMPLETE"))
                est.probe_s.append(rcj["probe_s"])
                est.rates[rid] = a.steps / rcj["train_s"]
                try:
                    repo.sync()
                    meta = {"run": rid, "arm": r["arm"], "seed": r["seed"], "steps": a.steps,
                            "ckpt_interval": a.ckpt_interval, "lane": a.lane, "lanes": a.lanes,
                            "session_stamp": stamp, "wall_total_s": round(time.time() - r["start"], 1),
                            "started_at_elapsed_h": r["start_elapsed_h"], "dry_run": a.dry_run,
                            "design": a.design, "cpu_check": st.get("cpu_check"),
                            "code_head": PC.env_info(a._sumo)["git_head"], "env": PC.env_info(a._sumo)}
                    summ = package_run(r["rd"], repo.wt / rel / rid, meta)
                    repo.commit_push([f"{rel}/{rid}"], f"phase B{' v2' if v2 else ''} run {rid} complete")
                    st["completed_now"].append(rid)
                    log(f"done {rid}: {summ['episodes']} episodes, collapse_final={summ['collapse_final']}, "
                        f"invalid_after_warmup={summ['invalid_actions_after_warmup_episodes']}, "
                        f"{summ['wall_train_s'] / 3600:.2f} h", logf)
                    shutil.rmtree(r["rd"], ignore_errors=True)
                except Exception as e:
                    st["failed"].append({"run": rid, "error": f"package/push: {e}"})
                    log(f"FAILED to push {rid}: {e}", logf)
            else:
                st["failed"].append({"run": rid, "rc": rc})
                log(f"FAILED {rid} rc={rc} (see {r['rd'] / 'child.log'})", logf)
        if running and elapsed_h() >= hard_h:
            for rid, r in running.items():
                os.killpg(r["p"].pid, signal.SIGKILL)
                r["p"].wait(); r["lg"].close()
                st["discarded"].append(rid)
                log(f"hard stop at {elapsed_h():.2f} h: killed and discarded {rid}", logf)
            running = {}
            st["deferred"] += [run_id(*r) for r in pending]
            pending = []
    push_status()
    repo.close()
    log(f"lane {a.lane}/{a.lanes} session end: completed now {len(st['completed_now'])}, already "
        f"{len(st['already_complete'])}, deferred {len(st['deferred'])}, failed {len(st['failed'])}, "
        f"discarded {len(st['discarded'])}", logf)
    return 1 if st["failed"] else 0


# ── health stage (Amendment 2 d) ────────────────────────────────────────────────────────────────
def health_episode(a):
    """Child: one health-check episode -> JSON in --run-dir."""
    import numpy as np
    sys.path.insert(0, str(STUDY_CODE))
    import rp_config as C
    import rp_demand
    from rp_episode import RPEpisode
    from rp_run import run_one
    spec = json.loads(a.health_episode)
    assert spec["seed"] not in EVAL_SEEDS
    out = Path(a.run_dir) / f"{spec['tag']}.json"
    if spec.get("design") == "v2":
        import torch as th
        th.set_num_threads(1)
        import rp_health as H
        if spec["kind"] == "baseline":
            r = H.baseline_episode(spec["ctrl"], spec["density"], spec["seed"], spec["window"], design="v2")
        else:
            from rp_masked_dqn import RPMaskedDQN
            model = RPMaskedDQN.load(spec["model"], device="cpu")
            r = H.rl_episode(model, spec["density"], spec["seed"], spec["window"], design="v2")
        res = {**{k: spec[k] for k in ("tag", "kind", "name", "density", "seed", "window")}, **r}
        tmp = out.with_suffix(".tmp")
        json.dump(res, open(tmp, "w"), default=str)
        os.replace(tmp, out)
        return
    if spec["kind"] == "baseline":
        row, _, _, _ = run_one(spec["ctrl"], "main", spec["density"], spec["seed"], spec["window"])
        extra = {}
    else:
        import torch as th
        th.set_num_threads(1)
        from rp_masked_dqn import RPMaskedDQN
        model = RPMaskedDQN.load(spec["model"], device="cpu")
        dem = rp_demand.demand_file("main", spec["density"], spec["seed"])
        ep = RPEpisode("main", [dem, str(C.TRAM_FILES[spec["window"]])], sumo_seed=spec["seed"],
                       demand_file=dem)
        ep.start()
        raw = np.zeros(5, int)
        pt_valid = pt_chosen = 0
        while ep.advance():
            m = ep.sched.mask()
            st = ep.sched.state()
            obs = ep.det.rl_observation(st["cur"], st["elapsed"])
            with th.no_grad():
                q = model.q_net(th.tensor(obs[None], dtype=th.float32))[0].numpy()
            raw[int(q.argmax())] += 1
            act, _ = model.predict(obs, deterministic=True, action_mask=m)
            unforced = m[C.PT] > 0.5 and ep.det.tram_max_wait() < C.TRAM_FORCE_S
            pt_valid += int(unforced)
            pt_chosen += int(unforced and int(act) == C.PT)
            ep.sched.apply(int(act), ep.t)
        row = ep.finish()
        extra = {**{f"raw_a{i}": int(raw[i]) for i in range(5)},
                 "pt_valid_unforced": pt_valid, "pt_chosen_unforced": pt_chosen}
    res = {**{k: spec[k] for k in ("tag", "kind", "name", "density", "seed", "window")},
           **{k: row.get(k) for k in ("car_e3", "tram_delay", "gridlock", "force_firings",
                                      "n_arrived_cars", "n_scheduled_cars", "coll_normal",
                                      "coll_internal", "teleports")}, **extra}
    tmp = out.with_suffix(".tmp")
    json.dump(res, open(tmp, "w"), default=str)
    os.replace(tmp, out)


def health_stage(a, logf: Path, status: Path, t0: float):
    from concurrent.futures import ThreadPoolExecutor
    work = Path(a.work)
    rel = pb_rel(a)
    v2 = a.design == "v2"
    repo = PushRepo(a.push_branch, work / "push_wt", logf, a.dry_run)
    repo.prepare()
    if v2:
        cc = cpu_check(a, logf)
        a._cpu_check = cc
        if not cc["pass"]:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            repo.sync()
            gdir = repo.wt / rel / "health"
            gdir.mkdir(parents=True, exist_ok=True)
            json.dump({"pass": False, "stage": "health cpu", "cpu_check": cc}, open(gdir / f"cpu_reject_{stamp}.json", "w"),
                      indent=1)
            repo.commit_push([f"{rel}/health/cpu_reject_{stamp}.json"],
                             f"phase B v2 health: CPU rejected ({cc['cpu']})")
            repo.close(); return 2
    seeds = [int(s) for s in a.seeds.split(",")] if a.seeds else SEEDS
    runs = [run_id(*r) for r in work_list(seeds)]
    missing = [r for r in runs if not run_complete(repo.wt, r, rel)[0]]
    if missing:
        log(f"health: {len(missing)} run(s) not complete: {missing}", logf)
        repo.close(); return 3
    hd = work / "health"
    hd.mkdir(parents=True, exist_ok=True)
    jobs = []
    for rid in runs:
        for s in HEALTH_SEEDS:
            for d in HEALTH_DENS:
                jobs.append({"tag": f"{rid}_{d}_{s}", "kind": "rl", "name": rid, "density": d,
                             "seed": s, "window": HEALTH_WINDOW, "design": a.design,
                             "model": str(repo.wt / rel / rid / "final.zip")})
    for b in HEALTH_BASELINES:
        for s in HEALTH_SEEDS:
            for d in HEALTH_DENS:
                jobs.append({"tag": f"{b.replace(':', '-')}_{d}_{s}", "kind": "baseline", "name": b,
                             "ctrl": b, "density": d, "seed": s, "window": HEALTH_WINDOW,
                             "design": a.design})
    todo = [j for j in jobs if not (hd / f"{j['tag']}.json").exists()]
    log(f"health: {len(jobs)} episodes, {len(todo)} to run, {a.parallel} workers", logf)

    def run(j):
        env = dict(os.environ, TMPDIR=str(work / "tmp"))
        with open(hd / f"{j['tag']}.log", "w") as lg:
            return subprocess.run([sys.executable, str(Path(__file__).resolve()), "--health-episode",
                                   json.dumps(j), "--run-dir", str(hd)], stdout=lg,
                                  stderr=subprocess.STDOUT, cwd=str(HERE), env=env).returncode
    (work / "tmp").mkdir(exist_ok=True)
    with ThreadPoolExecutor(a.parallel) as ex:
        rcs = list(ex.map(run, todo))
    res = [json.load(open(hd / f"{j['tag']}.json")) for j in jobs if (hd / f"{j['tag']}.json").exists()]
    if len(res) != len(jobs):
        log(f"health: only {len(res)}/{len(jobs)} episodes complete (nonzero rc {sum(1 for r in rcs if r)})", logf)
        repo.close(); return 1
    (write_health_v2 if v2 else write_health)(res, repo, logf, a)
    repo.close()
    return 0


def write_health_v2(res, repo, logf, a):
    """Amendment 4 H + corrigendum: executed-action collapse, max-red firings, baseline shadow
    counts, training gridlock / backlog record (descriptive). Diagnostic only."""
    sys.path.insert(0, str(STUDY_CODE))
    import rp_health as H
    rel = pb_rel(a)
    out = repo.wt / rel / "health"
    repo.sync()
    out.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in res for k in r))
    with open(out / "health_episodes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(res)
    mrows = []
    for n in dict.fromkeys(r["name"] for r in res):
        rs = [r for r in res if r["name"] == n]
        row = {"name": n, "kind": rs[0]["kind"], "episodes": len(rs),
               "car_e3_mean": round(sum(float(r["car_e3"]) for r in rs) / len(rs), 2),
               "tram_delay_mean": round(sum(float(r["tram_delay"]) for r in rs) / len(rs), 2),
               "gridlocks": sum(int(r["gridlock"]) for r in rs),
               "force_firings": sum(int(r["force_firings"]) for r in rs)}
        if rs[0]["kind"] == "rl":
            row.update(H.model_flags(rs, design="v2"))
            sj = repo.wt / rel / n / "summary.json"
            if sj.exists():
                sm = json.load(open(sj))
                row.update({k: sm.get(k) for k in ("training_gridlock_rate", "training_gridlock_rate_last_quarter",
                                                   "training_backlog_end_mean", "training_maxred_firings_total")})
        else:
            row.update(shadow_points=sum(int(r["maxred_shadow_points"]) for r in rs),
                       shadow_differs=sum(int(r["maxred_shadow_differs"]) for r in rs),
                       episodes_action_would_differ=sum(1 for r in rs if int(r["maxred_shadow_differs"]) > 0))
        mrows.append(row)
    mf = list(dict.fromkeys(k for r in mrows for k in r))
    with open(out / "health_models.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=mf); w.writeheader(); w.writerows(mrows)
    rl = [r for r in mrows if r["kind"] == "rl"]
    cc = getattr(a, "_cpu_check", {})
    L = ["# Training-health check v2 (PREREGISTRATION Amendment 4 H + corrigendum) — DIAGNOSTIC ONLY", "",
         f"Generated {time.strftime('%Y-%m-%d %H:%M')} by `rl/cloud/phase_b_kaggle.py --design v2 --stage health` "
         f"({'DRY RUN, NOT FOR ANALYSIS' if a.dry_run else 'Kaggle'}). CPU: `{cc.get('cpu')}` "
         f"(required `{REQUIRED_CPU}`; match {cc.get('match')}{', BYPASSED for a dry run' if cc.get('bypassed') else ''}).",
         "**Diagnostic only; never used for selection, eligibility or exclusion.**", "",
         f"Episodes: {len(res)} = {len(rl)} v2 models × seeds {list(HEALTH_SEEDS)} × {list(HEALTH_DENS)} "
         f"(window {HEALTH_WINDOW}, main) + frozen baselines {list(HEALTH_BASELINES)}. Validation seeds only. "
         "PROVISIONAL demand and network.", "",
         "Flags: **collapsed** = one EXECUTED action in ≥ 95 % of decisions (raw-argmax share shown); "
         "**max-red** = decision points where the max-red rule restricted the RL mask (by phase); "
         "**never PT** = PT valid without the force but never chosen; **gridlock** = arrived < 0.9 × scheduled. "
         "Training columns (descriptive): gridlocked training episodes overall / last quarter, mean "
         "insertion backlog at episode end.", "",
         f"Summary: collapsed {sum(r['collapsed'] for r in rl)}/{len(rl)}; with gridlocks "
         f"{sum(1 for r in rl if r['gridlocks'])}/{len(rl)}; never PT {sum(r['never_pt_when_detected'] for r in rl)}/{len(rl)}.", "",
         "| model | car E3 | tram | gridlocks | force | exec top | raw top | collapsed | max-red P1/P2/P3/P4 | never PT | train gridlock (all / last ¼) | train backlog |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rl:
        L.append(f"| {r['name']} | {r['car_e3_mean']} | {r['tram_delay_mean']} | {r['gridlocks']} | {r['force_firings']} | "
                 f"{r['exec_top_share']} | {r['raw_top_share']} | {r['collapsed']} | "
                 f"{r['maxred_firings_P1']}/{r['maxred_firings_P2']}/{r['maxred_firings_P3']}/{r['maxred_firings_P4']} | "
                 f"{r['never_pt_when_detected']} | {r.get('training_gridlock_rate')} / {r.get('training_gridlock_rate_last_quarter')} | "
                 f"{r.get('training_backlog_end_mean')} |")
    L += ["", "| baseline | car E3 | tram | gridlocks | force | shadow max-red points | ... action would differ | episodes affected |",
          "|---|---|---|---|---|---|---|---|"]
    for r in mrows:
        if r["kind"] == "baseline":
            L.append(f"| {r['name']} | {r['car_e3_mean']} | {r['tram_delay_mean']} | {r['gridlocks']} | {r['force_firings']} | "
                     f"{r['shadow_points']} | {r['shadow_differs']} | {r['episodes_action_would_differ']} |")
    L += ["", "Baselines never have max-red enforced (Amendment 4 B); shadow counts are descriptive. "
          "Means over 6 episodes per model; not test results."]
    (out / "TRAINING_HEALTH.md").write_text("\n".join(L) + "\n")
    repo.commit_push([f"{rel}/health"], "phase B v2 training-health check (diagnostic only)")


def write_health(res, repo, logf, a):
    out = repo.wt / PB_REL / "health"
    repo.sync()
    out.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in res for k in r))
    with open(out / "health_episodes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(res)
    names = list(dict.fromkeys(r["name"] for r in res))
    mrows = []
    for n in names:
        rs = [r for r in res if r["name"] == n]
        row = {"name": n, "kind": rs[0]["kind"], "episodes": len(rs),
               "car_e3_mean": round(sum(float(r["car_e3"]) for r in rs) / len(rs), 2),
               "tram_delay_mean": round(sum(float(r["tram_delay"]) for r in rs) / len(rs), 2),
               "gridlocks": sum(int(r["gridlock"]) for r in rs),
               "force_firings": sum(int(r["force_firings"]) for r in rs)}
        if rs[0]["kind"] == "rl":
            raw = [sum(int(r[f"raw_a{i}"]) for r in rs) for i in range(5)]
            top = max(raw) / max(1, sum(raw))
            row.update(raw_top_share=round(top, 4), collapsed=int(top >= 0.95),
                       pt_valid_unforced=sum(int(r["pt_valid_unforced"]) for r in rs),
                       pt_chosen_unforced=sum(int(r["pt_chosen_unforced"]) for r in rs))
            row["never_pt_when_detected"] = int(row["pt_valid_unforced"] > 0 and row["pt_chosen_unforced"] == 0)
        mrows.append(row)
    mf = list(dict.fromkeys(k for r in mrows for k in r))
    with open(out / "health_models.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=mf); w.writeheader(); w.writerows(mrows)
    rl = [r for r in mrows if r["kind"] == "rl"]
    L = ["# Training-health check (PREREGISTRATION Amendment 2 d) — DIAGNOSTIC ONLY", "",
         f"Generated {time.strftime('%Y-%m-%d %H:%M')} by `rl/cloud/phase_b_kaggle.py --stage health` "
         f"({'DRY RUN, NOT FOR ANALYSIS' if a.dry_run else 'Kaggle'}).",
         "**This check is diagnostic only. It is never used for selection, eligibility or exclusion "
         "(PREREGISTRATION §4a and Amendment 2 c are unchanged).**", "",
         f"Episodes: {len(res)} = {len(rl)} models × seeds {list(HEALTH_SEEDS)} × {list(HEALTH_DENS)} "
         f"(window {HEALTH_WINDOW}, main scenario) + frozen baselines {list(HEALTH_BASELINES)} on the same cells. "
         "Validation seeds only. PROVISIONAL demand and network.", "",
         "Flags: **collapsed** = one action is the unmasked argmax in ≥ 95 % of the model's decisions "
         "(D10 rule applied to these episodes); **never PT** = PT was valid without the 60 s force (tram "
         "detected) but never chosen; **force** = 60 s force firings; **gridlock** = episodes with "
         "arrived < 0.9 × scheduled.", "",
         f"Summary: collapsed {sum(r['collapsed'] for r in rl)}/{len(rl)}; never PT "
         f"{sum(r['never_pt_when_detected'] for r in rl)}/{len(rl)}; with force firings "
         f"{sum(1 for r in rl if r['force_firings'])}/{len(rl)}; with gridlocks "
         f"{sum(1 for r in rl if r['gridlocks'])}/{len(rl)}.", "",
         "| model | car E3 | tram | gridlocks | force | top share | collapsed | PT valid / chosen | never PT |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in rl:
        L.append(f"| {r['name']} | {r['car_e3_mean']} | {r['tram_delay_mean']} | {r['gridlocks']} | "
                 f"{r['force_firings']} | {r['raw_top_share']} | {r['collapsed']} | "
                 f"{r['pt_valid_unforced']} / {r['pt_chosen_unforced']} | {r['never_pt_when_detected']} |")
    L += ["", "| baseline | car E3 | tram | gridlocks | force |", "|---|---|---|---|---|"]
    for r in mrows:
        if r["kind"] == "baseline":
            L.append(f"| {r['name']} | {r['car_e3_mean']} | {r['tram_delay_mean']} | {r['gridlocks']} | {r['force_firings']} |")
    L += ["", "Per-episode data: `health_episodes.csv`; per-model: `health_models.csv`. Means are over "
          "6 episodes per model (1x/2x/3x pooled) and are not test results."]
    (out / "TRAINING_HEALTH.md").write_text("\n".join(L) + "\n")
    repo.commit_push([f"{PB_REL}/health"], "phase B training-health check (diagnostic only)")


# ── main ────────────────────────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="Phase B Kaggle runner (see module docstring)")
    ap.add_argument("--stage", choices=("train", "health"), default="train")
    ap.add_argument("--lane", type=int, default=0)
    ap.add_argument("--lanes", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--budget-h", type=float, default=SESSION_H)
    ap.add_argument("--margin-min", type=float, default=45.0)
    ap.add_argument("--hard-stop-min", type=float, default=20.0)
    ap.add_argument("--prior-run-h", type=float, default=None,
                    help="prior training hours per run (default: platform-check figure scaled by steps)")
    ap.add_argument("--poll-s", type=float, default=30.0)
    ap.add_argument("--work", default=os.environ.get("PB_WORK", "/kaggle/temp/phase_b"))
    ap.add_argument("--status-dir", default=None, help="default /kaggle/working/phase_b_lane<k>")
    ap.add_argument("--push-branch", default="kaggle-runs")
    ap.add_argument("--gate", choices=("run", "skip"), default="run")
    ap.add_argument("--gate-reference", default=None)
    ap.add_argument("--sumo-home", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--design", choices=("v1", "v2"), default="v1",
                    help="v1 (default, Phase B v1) or v2 (PREREGISTRATION Amendment 4)")
    ap.add_argument("--dry-run-allow-cpu", action="store_true",
                    help="v2 dry runs only: bypass the Intel Xeon CPU check (recorded)")
    ap.add_argument("--steps", type=int, default=STEPS)
    ap.add_argument("--ckpt-interval", type=int, default=CKPT)
    ap.add_argument("--seeds", default=None, help="dry run only: comma list of training seeds")
    # internal child modes
    ap.add_argument("--do-run", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--health-episode", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--arm", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--seed", type=int, default=None, help=argparse.SUPPRESS)
    ap.add_argument("--run-dir", default=None, help=argparse.SUPPRESS)
    a = ap.parse_args()

    if a.do_run:
        PC.setup_sumo(a.sumo_home)
        return do_run(a)
    if a.health_episode:
        PC.setup_sumo(a.sumo_home)
        return health_episode(a)

    if a.dry_run_allow_cpu and not a.dry_run:
        sys.exit("--dry-run-allow-cpu is refused without --dry-run")
    if not (a.lanes >= 1 and 0 <= a.lane < a.lanes):
        sys.exit("need --lanes >= 1 and 0 <= --lane < --lanes")
    if not 1 <= a.parallel <= 4:
        sys.exit("--parallel must be 1..4")
    if not a.dry_run:
        if a.steps != STEPS or a.ckpt_interval != CKPT or a.seeds or a.prior_run_h is not None:
            sys.exit("--steps/--ckpt-interval/--seeds/--prior-run-h are dry-run only "
                     "(pre-registered protocol)")
        if a.push_branch != "kaggle-runs" or a.gate_reference:
            sys.exit("--push-branch/--gate-reference are dry-run only")
    elif a.push_branch == "kaggle-runs":
        sys.exit("--dry-run must push to a branch other than kaggle-runs")
    t0 = float(os.environ.get("SESSION_T0", time.time()))
    a._sumo = PC.setup_sumo(a.sumo_home)
    work = Path(a.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    (work / "tmp").mkdir(exist_ok=True)
    os.environ["TMPDIR"] = str(work / "tmp")
    a.work = str(work)
    sd = Path(a.status_dir or f"/kaggle/working/phase_b{'_v2' if a.design == 'v2' else ''}_lane{a.lane}")
    sd.mkdir(parents=True, exist_ok=True)
    logf, status = sd / "lane.log", sd / "progress.json"
    log(f"phase B {a.design} {a.stage} lane {a.lane}/{a.lanes} parallel {a.parallel} branch {a.push_branch} "
        f"steps {a.steps} {'DRY RUN' if a.dry_run else ''} (elapsed at start "
        f"{(time.time() - t0) / 3600:.2f} h)", logf)
    rc = (train_stage if a.stage == "train" else health_stage)(a, logf, status, t0)
    nfiles = sum(1 for _ in sd.rglob("*"))
    log(f"exit rc={rc}; {nfiles} file(s) in {sd}", logf)
    sys.exit(rc)


if __name__ == "__main__":
    main()

"""
v3_kaggle.py — single entry script for the v3 exploratory follow-up on Kaggle CPU notebooks
(PREREGISTRATION Amendment 5; rl/results/real_plan_study/v3_exploratory/V3_PLAN.md). EXPLORATORY.

  python rl/cloud/v3_kaggle.py --stage v3train --lane $LANE --lanes $LANES
  python rl/cloud/v3_kaggle.py --stage v3eval  --lane $LANE --lanes $LANES
  python rl/cloud/v3_kaggle.py --stage verify-only

All work comes from the FROZEN job list v3_exploratory/jobs_v3.json (sha256 must equal
v3_episode.FROZEN_JOBS_V3_SHA256 outside --dry-run). Lane k of N takes the items whose index/order
% N == k. Outputs go to branch kaggle-runs under rl/results/real_plan_study/v3_exploratory/
({train/<run>, units/<unit>, eval/MODELS.json, gates, lanes}); pushes use fetch-rebase-retry
(phase_b_kaggle.PushRepo); the token is read from $GITHUB_TOKEN by a credential helper at run time and
is never printed, logged, written or stored. Every item is atomic per session and skipped when it is
already complete on the push branch (MANIFEST sha256 verified), so a lane can be re-run any number of
times (resumable). 12 h session budget: an item starts only if elapsed + expected + 30 min margin <
12 h (elapsed from $SESSION_T0); a hard stop 15 min before the cap kills and discards unfinished items.

Session gate (every stage, before any study work):
  1. CPU: /proc/cpuinfo "model name" must be "Intel(R) Xeon(R) CPU @ 2.20GHz", else a gate report
     with the CPU is pushed and the session exits rc 2 without running anything.
  2. Episode gate: the 4 gate episodes of jobs_v3.json (validation seed 101) must equal, field by
     field, the Mac reference rl/cloud/reference/v3/gate_episodes_mac.csv (simulation and greedy
     inference are byte-identical across platforms); the two v2-path episodes must also equal the
     Kaggle health CSV @831acc1. Two of them drive Phase B v2 models in v3 mode, so the forced
     actuated green itself is checked on every Kaggle session.
  3. v3train only — training determinism: the v3 smoke command (eps, seed 5101, 10 000 steps,
     ckpt 2 500, --forced-green actuated) twice concurrently: both identical to each other
     (policy-parameter sha256 + train_log) AND to rl/cloud/reference/kaggle_smoke_reference_v3.json
     on the push branch, AND their warm-up rows (episodes ending at num_timesteps <= 1 000, before any
     gradient update) equal to the Mac reference rl/cloud/reference/v3/mac_smoke_v3.json. Kaggle
     training is not bit-identical to the Mac after the first update (KAGGLE_DETERMINISM.md), so the
     full Kaggle reference is created by the first passing gate of LANE 0 (other lanes wait for it up
     to --ref-wait-min).
Stages:
  v3train  the lane's training runs (16 runs eps_5101..5116, up to --parallel at a time): rp_train.py
           --design v2 --arm eps --forced-green actuated, 200 000 steps, ckpt 10 000; D10 collapse
           probe (executed actions, v3 mask) on every checkpoint + final; pushes train/<run>/ with
           final.zip, checkpoints, logs, collapse.csv, summary.json (incl. forced-green totals),
           MANIFEST.json. Never pushes replay buffers or resume state.
  v3eval   requires all 16 training runs complete; freezes their final.zip sha256 in eval/MODELS.json
           on the first eval session (later sessions verify). Units = validation units (8 episodes)
           and evaluation units (40 episodes, seeds 20001-20020 x 0809/1700): pushes
           units/<unit>/{episodes.csv, greens.csv.gz, forced_greens.csv.gz, MANIFEST.json}.
  verify-only  CPU + episode gate only.
--dry-run: push branch must not be kaggle-runs; evaluation seeds replaced by --dry-run-seeds (< 10000;
any seed >= 10000 raises); --dry-run-allow-cpu, --steps/--ckpt-interval/--train-seeds/--dry-run-units
and --gate-reference are refused without it.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import os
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
V3_CODE = STUDY_CODE / "v3"
for p in (str(HERE), str(V3_CODE), str(STUDY_CODE / "phase_c"), str(STUDY_CODE), str(RL)):
    if p not in sys.path:
        sys.path.insert(0, p)
import platform_check as PC                      # noqa: E402
import phase_b_kaggle as PB                      # noqa: E402  (PushRepo, cpu_check, gate, package_run, Estimator)
import phase_c_kaggle as PCK                     # noqa: E402  (jdump, as_cell, write_csv, write_greens_gz, git_blob)
import v3_episode as V                           # noqa: E402

V3_REL = V.V3_REL
MODELS_BRANCH = "kaggle-runs"
KAGGLE_REF_REL = "rl/cloud/reference/kaggle_smoke_reference_v3.json"
SESSION_H = 12.0
LEARNING_STARTS = 1000                           # rp_train.HYPER
# priors (replaced by live measurements): Phase B v2 slowest run on Kaggle (train + probe, 4 in
# parallel) 10 288 s; Phase C v2 eps unit means 199/250/291 s (1x/2x/3x, 40 episodes, 4 parallel);
# x 1.25 for the v3 detector reads (replica units were 18-37 % slower than mp:headlink in Phase C)
PRIOR_RUN_S = 10288 * 1.25
PRIOR_UNIT_S = {"1x": 250.0, "2x": 315.0, "3x": 365.0, "val": 90.0}
log = PB.log


# ── session ─────────────────────────────────────────────────────────────────────────────────────
class Session:
    def __init__(self, a, logf: Path, t0: float):
        self.a, self.logf, self.t0 = a, logf, t0
        self.work = Path(a.work)
        self.stamp = time.strftime("%Y%m%d-%H%M%S")
        self.jobs_path = V.JOBS_V3
        self.jobs_sha = V.PE.file_sha256(self.jobs_path)
        if not a.dry_run:
            V.frozen_jobs(self.jobs_path)        # hash check (raises)
        self.jobs = json.load(open(self.jobs_path))
        ev = self.jobs["eval"]
        if a.dry_run:
            self.eval_seeds = [int(s) for s in a.dry_run_seeds.split(",")]
            for s in self.eval_seeds:
                V.check_seed(s, dry_run=True)
        else:
            self.eval_seeds = list(ev["eval_seeds"])
        self.windows = list(ev["windows"])
        self.repo = PB.PushRepo(a.push_branch, self.work / "push_wt", logf, a.dry_run)
        self.src = PB.PushRepo(MODELS_BRANCH, self.work / "unused_wt", logf, a.dry_run)
        self.env = PC.env_info(a._sumo)
        self.cpu = None

    def elapsed_h(self) -> float:
        return (time.time() - self.t0) / 3600

    def push_json(self, rel: str, obj: dict, msg: str) -> str:
        self.repo.sync()
        p = self.repo.wt / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        PCK.jdump(obj, p)
        return self.repo.commit_push([rel], msg)

    def v2_model(self, name: str) -> str:
        m = next(x for x in self.jobs["v2_models"] if x["name"] == name)
        return self.blob_model(m["model_path"], m["model_sha256"])

    def blob_model(self, path_rel: str, sha: str) -> str:
        dest = self.work / "models" / path_rel
        if not dest.exists() or V.PE.file_sha256(dest) != sha:
            PCK.git_blob(self.src, f"origin/{MODELS_BRANCH}:{path_rel}", dest)
        h = V.PE.file_sha256(dest)
        if h != sha:
            raise RuntimeError(f"model sha256 mismatch {path_rel}: {h} != {sha}")
        return str(dest)

    def spec(self, base: dict, seed: int, window: str) -> dict:
        tag = f"{base['label']}__{base['scenario']}_{base['density']}_{seed}_{window}"
        return {**base, "seed": int(seed), "window": window, "tag": tag, "dry_run": bool(self.a.dry_run),
                "jobs_path": str(self.jobs_path), "work": str(self.work)}

    def prepare_demand(self, specs: list[dict]):
        """Sequentially before a parallel batch (no write races); seeds checked first."""
        V.PE.redirect_demand(self.work)
        for s in specs:
            V.check_seed(s["seed"], self.a.dry_run, self.jobs_path)
            V.PE.demand_path(s["scenario"], s["density"], s["seed"])


# ── episode pool (one child process per episode) ────────────────────────────────────────────────
def child_episode(a):
    PC.setup_sumo(a.sumo_home)
    spec = json.loads(a.episode)
    V.PE.redirect_demand(spec["work"])
    row, greens, fx = V.run_spec(spec, spec.get("model_file"), spec["dry_run"], spec["jobs_path"])
    PCK.jdump({"row": row, "greens": greens, "fx": fx}, Path(a.out_dir) / f"{spec['tag']}.json")


def run_pool(a, logf, specs: list[dict], out_dir: Path, stop_fn=lambda: False):
    """At most a.parallel children; kills everything when stop_fn() (hard stop). Completion is
    checked by PID and by the expected output file (never by grepping process lists)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "logs").mkdir(exist_ok=True)
    todo = [s for s in specs if not (out_dir / f"{s['tag']}.json").exists()]
    running, failed, killed = {}, [], False
    while todo or running:
        while todo and len(running) < a.parallel and not killed:
            s = todo.pop(0)
            cmd = [sys.executable, str(Path(__file__).resolve()), "--episode", json.dumps(s), "--out-dir",
                   str(out_dir)] + (["--sumo-home", a.sumo_home] if a.sumo_home else [])
            lg = open(out_dir / "logs" / f"{s['tag']}.log", "w")
            p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(HERE),
                                 env=dict(os.environ, TMPDIR=str(Path(a.work) / "tmp")), start_new_session=True)
            with open(Path(a.work) / "pids.txt", "a") as f:
                f.write(f"{p.pid} {s['tag']}\n")
            running[s["tag"]] = (p, lg)
        time.sleep(a.poll_s)
        for tag in list(running):
            p, lg = running[tag]
            rc = p.poll()
            if rc is None:
                continue
            lg.close()
            del running[tag]
            if rc != 0 or not (out_dir / f"{tag}.json").exists():
                failed.append({"tag": tag, "rc": rc})
                log(f"episode FAILED {tag} rc={rc} (log {out_dir / 'logs' / (tag + '.log')})", logf)
        if running and stop_fn():
            for tag, (p, lg) in running.items():
                os.killpg(p.pid, signal.SIGKILL)
                p.wait(); lg.close()
            running, todo, killed = {}, [], True
    res = {s["tag"]: json.load(open(out_dir / f"{s['tag']}.json"))
           for s in specs if (out_dir / f"{s['tag']}.json").exists()}
    return res, failed, killed


# ── gates ───────────────────────────────────────────────────────────────────────────────────────
def episode_gate(S: Session) -> dict:
    """The 4 platform-independent gate episodes vs the Mac reference (+ Kaggle health CSV)."""
    a, g = S.a, S.jobs["gate"]
    ref_path = Path(a.gate_reference) if a.gate_reference else REPO / g["mac_reference"]
    rep = {"mac_reference": str(ref_path.relative_to(REPO)) if ref_path.is_relative_to(REPO) else str(ref_path)}
    if not a.gate_reference and V.PE.file_sha256(ref_path) != g["mac_reference_sha256"]:
        return {**rep, "pass": False, "failed_at": "mac reference sha256"}
    mac = {r["tag"]: r for r in csv.DictReader(open(ref_path))}
    hdest = S.work / "gate" / "health_episodes_831acc1.csv"
    PCK.git_blob(S.src, f"{g['health_commit']}:{g['health_csv']}", hdest)
    if V.PE.file_sha256(hdest) != g["health_csv_sha256"]:
        return {**rep, "pass": False, "failed_at": "health csv sha256"}
    health = {r["tag"]: r for r in csv.DictReader(open(hdest))}
    specs = []
    for e in g["episodes"]:
        base = {"kind": e["kind"], "mode": e["mode"], "label": e["tag"], "scenario": g["scenario"],
                "density": e["density"], "unit": "gate", "block": "gate"}
        if e["kind"] == "rl":
            base["model_file"] = S.v2_model(e["model"])
        else:
            base["ctrl"] = e["ctrl"]
        sp = S.spec(base, g["seed"], g["window"])
        sp["tag"] = e["tag"]
        specs.append(sp)
    S.prepare_demand(specs)
    gd = S.work / "gate" / S.stamp
    t0 = time.time()
    res, failed, _ = run_pool(a, S.logf, specs, gd)
    rep["seconds"] = round(time.time() - t0, 1)
    eps, ok = [], not failed
    skip = {"tag", "kind", "mode", "density", "seed", "window"}
    for e, s in zip(g["episodes"], specs):
        r = res.get(s["tag"])
        if r is None:
            eps.append({"tag": e["tag"], "ran": False}); ok = False
            continue
        row = r["row"]
        ref = mac[e["tag"]]
        diffs = {c: [ref[c], PCK.as_cell(row.get(c))] for c in ref if c not in skip
                 and ref[c] != PCK.as_cell(row.get(c))}
        item = {"tag": e["tag"], "fields_compared": sum(1 for c in ref if c not in skip), "equal_mac": not diffs,
                "diffs_mac": diffs}
        ok &= not diffs
        if e["health_tag"]:
            h = health[e["health_tag"]]
            hd = {c: [h[c], PCK.as_cell(row.get(c))] for c in h if c not in PCK.IDENT
                  and h[c] != PCK.as_cell(row.get(c))}
            item.update(equal_kaggle_health_831acc1=not hd, diffs_health=hd)
            ok &= not hd
        eps.append(item)
    shutil.rmtree(gd, ignore_errors=True)
    rep.update(episodes=eps, failed=failed)
    rep["pass"] = bool(ok)
    log(f"episode gate {'PASS' if ok else 'FAIL'}: {sum(1 for e in eps if e.get('equal_mac'))}/{len(specs)} equal "
        f"to the Mac reference ({rep['seconds']} s)", S.logf)
    return rep


def warmup_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if int(r["num_timesteps"]) <= LEARNING_STARTS]


def train_gate(S: Session) -> dict:
    """Training determinism: two concurrent v3 smoke runs vs each other, the Kaggle reference and
    (warm-up rows only) the Mac reference."""
    a, tr = S.a, S.jobs["train"]
    S.repo.sync()
    ref_wt = S.repo.wt / KAGGLE_REF_REL
    if not ref_wt.exists() and a.lane != 0 and not a.gate_reference:
        log(f"waiting up to {a.ref_wait_min} min for lane 0 to push {KAGGLE_REF_REL}", S.logf)
        t_end = time.time() + 60 * a.ref_wait_min
        while not ref_wt.exists() and time.time() < t_end:
            time.sleep(60)
            S.repo.sync()
        if not ref_wt.exists():
            return {"pass": False, "failed_at": f"no Kaggle smoke reference after {a.ref_wait_min} min "
                                                f"(only lane 0 creates it)"}
    ref_path = Path(a.gate_reference) if a.gate_reference else ref_wt
    rep = PB.gate(S.work, ref_path, S.logf, tr["smoke_args"])
    mac = json.load(open(REPO / tr["mac_smoke_reference"]))
    if not a.gate_reference and V.PE.file_sha256(REPO / tr["mac_smoke_reference"]) != tr["mac_smoke_reference_sha256"]:
        rep.update(pass_mac_warmup=False, mac_warmup_note="mac smoke reference sha256 mismatch")
    else:
        g1 = [{k: v for k, v in x.items() if k != "wall_s"}
              for x in csv.DictReader(open(S.work / "gate" / "g1" / "train_log.csv"))]
        mw, kw = warmup_rows(mac["train_log_rows"]), warmup_rows(g1)
        rep.update(mac_warmup_rows=len(mw), pass_mac_warmup=bool(mw) and mw == kw,
                   mac_warmup_first_diff=PB.first_diff(mw, kw))
    rep["pass"] = bool(rep["pass"] and rep["pass_mac_warmup"])
    rep["kaggle_reference_path"] = KAGGLE_REF_REL
    return rep


def session_gate(S: Session, stage: str) -> bool:
    """CPU -> episode gate -> (v3train) training determinism; the report is always pushed."""
    a = S.a
    cc = PB.cpu_check(a, S.logf)
    S.cpu = cc
    gname = f"{V3_REL}/gates/gate_{stage}_lane{a.lane}of{a.lanes}_{S.stamp}.json"
    rep = {"stage": stage, "lane": a.lane, "lanes": a.lanes, "cpu_check": cc, "dry_run": a.dry_run,
           "jobs_sha256": S.jobs_sha, "env": S.env, "session_stamp": S.stamp, "exploratory": True}
    if not cc["pass"]:
        rep.update({"pass": False, "failed_at": "cpu"})
        S.push_json(gname, rep, f"v3 gate {stage} lane {a.lane}/{a.lanes}: FAIL (CPU {cc['cpu']})")
        return False
    rep["episode_gate"] = eg = episode_gate(S)
    ok = eg["pass"]
    new_ref = None
    if ok and stage == "v3train":
        rep["train_gate"] = tg = train_gate(S)
        ok = tg["pass"]
        if ok and tg.get("created_reference") and not a.gate_reference:
            if a.lane == 0:
                new_ref = {**tg["created_reference"], "cpu": cc["cpu"],
                           "source": f"first passing v3 gate (lane 0, session {S.stamp})"}
            else:
                ok = tg["pass"] = False
                tg["failed_at"] = "Kaggle smoke reference missing on a lane other than 0"
    rep["pass"] = bool(ok)
    S.repo.sync()
    paths = [gname]
    p = S.repo.wt / gname
    p.parent.mkdir(parents=True, exist_ok=True)
    PCK.jdump(rep, p)
    if new_ref is not None and not (S.repo.wt / KAGGLE_REF_REL).exists():
        (S.repo.wt / KAGGLE_REF_REL).parent.mkdir(parents=True, exist_ok=True)
        PCK.jdump(new_ref, S.repo.wt / KAGGLE_REF_REL)
        paths.append(KAGGLE_REF_REL)
    S.repo.commit_push(paths, f"v3 gate {stage} lane {a.lane}/{a.lanes}: {'PASS' if ok else 'FAIL'}"
                              f"{' (DRY RUN)' if a.dry_run else ''}")
    return ok


# ── v3train ─────────────────────────────────────────────────────────────────────────────────────
def do_run(a):
    """Child: one complete training run in --run-dir (train/ + collapse.csv + RUN_COMPLETE)."""
    rd = Path(a.run_dir)
    tr, tmp = rd / "train", rd / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    cmd = [sys.executable, str(STUDY_CODE / "rp_train.py"), "--seed", str(a.seed), "--steps", str(a.steps),
           "--ckpt-interval", str(a.ckpt_interval), "--out-dir", str(tr), "--arm", "eps", "--design", "v2",
           "--forced-green", "actuated"]
    with open(rd / "train.log", "a") as lg:
        rc = subprocess.run(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(STUDY_CODE),
                            env=dict(os.environ, TMPDIR=str(tmp))).returncode
    t_train = time.time() - t0
    if rc != 0 or not (tr / "DONE").exists():
        sys.exit(f"training failed rc={rc}")
    os.environ["TMPDIR"] = str(tmp)
    t1 = time.time()
    cks = sorted(tr.glob("ck_*_steps.zip"), key=lambda p: int(p.stem.split("_")[1]))
    rows = [{"checkpoint": p.name, **V.collapse_probe(p, tmp)} for p in cks + [tr / "final.zip"]]
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with open(rd / "collapse.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(rows)
    json.dump({"train_s": round(t_train, 1), "probe_s": round(time.time() - t1, 1), "probe_episodes": len(rows)},
              open(rd / "RUN_COMPLETE", "w"))
    shutil.rmtree(tmp, ignore_errors=True)


def package_v3(rd: Path, dst: Path, meta: dict) -> dict:
    """phase_b_kaggle.package_run (v2 summary) + v3 forced-green totals; MANIFEST rewritten last."""
    summ = PB.package_run(rd, dst, meta)
    tl = list(csv.DictReader(open(dst / "train_log.csv")))
    al = list(csv.DictReader(open(dst / "action_log.csv")))
    fin = next(r for r in csv.DictReader(open(dst / "collapse.csv")) if r["checkpoint"] == "final.zip")
    num = lambda k: sum(int(r[k] or 0) for r in tl)          # noqa: E731
    summ.update(exploratory=True, amendment="PREREGISTRATION Amendment 5", forced_green="actuated",
                training_fx_starts=num("fx_starts"), training_fx_ext_points=num("fx_ext_points"),
                training_fx_extended=num("fx_extended"), training_fx_end_gap=num("fx_end_gap"),
                training_fx_end_max=num("fx_end_max"), training_fx_end_tram_force=num("fx_end_tram_force"),
                training_fx_actuated_s_total=num("fx_actuated_s_total"),
                n_fx_forced_steps=sum(int(r["n_fx_forced"]) for r in al),
                collapse_final_alternation_like=fin.get("alternation_like"),
                collapse_final_alternation_share=fin.get("alternation_share"))
    json.dump(summ, open(dst / "summary.json", "w", newline="\n"), indent=1)
    man = {"run": meta["run"], "complete": True, "exploratory": True,
           "note": "NOT a replay buffer or resume state; pushed files only",
           "files": {p.name: PB.sha256(p) for p in sorted(dst.iterdir()) if p.name != "MANIFEST.json"}}
    json.dump(man, open(dst / "MANIFEST.json", "w", newline="\n"), indent=1)
    return summ


def train_stage(S: Session, status: Path) -> int:
    a, logf, tr = S.a, S.logf, S.jobs["train"]
    rel = tr["out_rel"]
    runs = tr["runs"]
    if a.dry_run and a.train_seeds:
        keep = {int(x) for x in a.train_seeds.split(",")}
        runs = [r for r in runs if r["seed"] in keep]
    mine = [r for i, r in enumerate(runs) if i % a.lanes == a.lane]
    st = {"stage": "v3train", "lane": a.lane, "lanes": a.lanes, "branch": a.push_branch, "dry_run": a.dry_run,
          "cpu_check": S.cpu, "assigned": [r["run"] for r in mine], "already_complete": [], "completed_now": [],
          "failed": [], "deferred": [], "discarded": [], "run_seconds": {}, "session_stamp": S.stamp,
          "budget_h": a.budget_h, "margin_min": a.margin_min, "steps": a.steps}
    pending = []
    for r in mine:
        ok, why = PB.run_complete(S.repo.wt, r["run"], rel)
        (st["already_complete"].append(r["run"]) if ok else pending.append(r))
        log(f"{r['run']}: {'complete (' + why + '), skipped' if ok else 'to run (' + why + ')'}", logf)

    def save_status():
        st["elapsed_h"] = round(S.elapsed_h(), 3)
        PCK.jdump(st, status)

    n_probe = a.steps // a.ckpt_interval + 1
    est = PB.Estimator(a.steps, n_probe, PRIOR_RUN_S * a.steps / tr["steps"] / 3600)
    hard_h = a.budget_h - a.hard_stop_min / 60
    running = {}
    while pending or running:
        while pending and len(running) < a.parallel:
            exp_h = est.expected_s() / 3600
            if S.elapsed_h() + exp_h + a.margin_min / 60 >= a.budget_h:
                log(f"budget: elapsed {S.elapsed_h():.2f} h + expected {exp_h:.2f} h + margin; deferring "
                    f"{len(pending)} run(s)", logf)
                st["deferred"] += [r["run"] for r in pending]
                pending = []
                break
            r = pending.pop(0)
            rd = S.work / "runs" / r["run"]
            shutil.rmtree(rd, ignore_errors=True)         # incomplete earlier attempt: from scratch
            rd.mkdir(parents=True)
            cmd = [sys.executable, str(Path(__file__).resolve()), "--do-run", "--seed", str(r["seed"]),
                   "--run-dir", str(rd), "--steps", str(a.steps), "--ckpt-interval", str(a.ckpt_interval)] \
                + (["--sumo-home", a.sumo_home] if a.sumo_home else [])
            lg = open(rd / "child.log", "w")
            p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(HERE), start_new_session=True)
            with open(S.work / "pids.txt", "a") as f:
                f.write(f"{p.pid} {r['run']}\n")
            running[r["run"]] = {"p": p, "lg": lg, "rd": rd, "seed": r["seed"], "start": time.time(),
                                 "start_elapsed_h": round(S.elapsed_h(), 3)}
            log(f"start {r['run']} (pid {p.pid}; expected {exp_h:.2f} h)", logf)
        save_status()
        if not running:
            break
        time.sleep(a.poll_s)
        for rid in list(running):
            r = running[rid]
            lr = PB.last_row(r["rd"] / "train" / "train_log.csv")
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
                wall = round(time.time() - r["start"], 1)
                try:
                    S.repo.sync()
                    meta = {"run": rid, "arm": "eps", "seed": r["seed"], "steps": a.steps,
                            "ckpt_interval": a.ckpt_interval, "lane": a.lane, "lanes": a.lanes,
                            "session_stamp": S.stamp, "wall_total_s": wall,
                            "started_at_elapsed_h": r["start_elapsed_h"], "dry_run": a.dry_run, "design": "v2",
                            "cpu_check": S.cpu, "code_head": S.env.get("git_head"), "env": S.env,
                            "jobs_sha256": S.jobs_sha}
                    summ = package_v3(r["rd"], S.repo.wt / rel / rid, meta)
                    S.repo.commit_push([f"{rel}/{rid}"], f"v3 train run {rid} complete"
                                                         f"{' (DRY RUN)' if a.dry_run else ''}")
                    st["completed_now"].append(rid)
                    st["run_seconds"][rid] = wall
                    log(f"done {rid}: {summ['episodes']} episodes, collapse_final={summ['collapse_final']}, "
                        f"forced greens {summ['training_fx_starts']}, {summ['wall_train_s'] / 3600:.2f} h", logf)
                    shutil.rmtree(r["rd"], ignore_errors=True)
                except Exception as e:                    # noqa: BLE001
                    st["failed"].append({"run": rid, "error": f"package/push: {e}"})
                    log(f"FAILED to push {rid}: {e}", logf)
            else:
                st["failed"].append({"run": rid, "rc": rc})
                log(f"FAILED {rid} rc={rc} (see {r['rd'] / 'child.log'})", logf)
        if running and S.elapsed_h() >= hard_h:
            for rid, r in running.items():
                os.killpg(r["p"].pid, signal.SIGKILL)
                r["p"].wait(); r["lg"].close()
                st["discarded"].append(rid)
                log(f"hard stop at {S.elapsed_h():.2f} h: killed and discarded {rid}", logf)
            running = {}
            st["deferred"] += [r["run"] for r in pending]
            pending = []
    save_status()
    push_status(S, status, "v3train")
    log(f"lane {a.lane}/{a.lanes} v3train end: completed now {len(st['completed_now'])}, already "
        f"{len(st['already_complete'])}, deferred {len(st['deferred'])}, failed {len(st['failed'])}, "
        f"discarded {len(st['discarded'])}", logf)
    return 1 if st["failed"] else 0


def push_status(S: Session, status: Path, stage: str):
    try:
        S.repo.sync()
        rel = f"{V3_REL}/lanes/{stage}_lane{S.a.lane}of{S.a.lanes}_{S.stamp}.json"
        d = S.repo.wt / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(status, d)
        S.repo.commit_push([rel], f"v3 {stage} lane {S.a.lane}/{S.a.lanes} status {S.stamp}")
    except Exception as e:                                # noqa: BLE001  (best effort)
        log(f"status push failed: {e}", S.logf)


# ── v3eval ──────────────────────────────────────────────────────────────────────────────────────
def frozen_v3_models(S: Session) -> dict | None:
    """{run: {model_path, model_sha256}} of the 16 training runs, frozen in eval/MODELS.json."""
    tr = S.jobs["train"]
    runs = tr["runs"]
    if S.a.dry_run and S.a.train_seeds:
        keep = {int(x) for x in S.a.train_seeds.split(",")}
        runs = [r for r in runs if r["seed"] in keep]
    S.repo.sync()
    models, missing = {}, []
    for r in runs:
        ok, why = PB.run_complete(S.repo.wt, r["run"], tr["out_rel"])
        if not ok:
            missing.append(f"{r['run']} ({why})")
            continue
        man = json.load(open(S.repo.wt / tr["out_rel"] / r["run"] / "MANIFEST.json"))
        models[r["run"]] = {"model_path": f"{tr['out_rel']}/{r['run']}/final.zip",
                            "model_sha256": man["files"]["final.zip"]}
    if missing:
        log(f"v3eval refused: training runs not complete on {S.a.push_branch}: {missing}", S.logf)
        return None
    rel = f"{V3_REL}/eval/MODELS.json"
    mf = S.repo.wt / rel
    if mf.exists():
        frozen = json.load(open(mf))["models"]
        if frozen != models:
            raise RuntimeError(f"{rel} differs from the training manifests; refusing to evaluate")
    else:
        S.push_json(rel, {"frozen": True, "exploratory": True, "models": models, "session_stamp": S.stamp,
                          "dry_run": S.a.dry_run}, "v3 eval: freeze the v3 model hashes")
    return models


def unit_complete(wt: Path, rel_dir: str, n_expected: int, dry: bool) -> tuple[bool, str]:
    d = wt / rel_dir
    mf = d / "MANIFEST.json"
    if not mf.exists():
        return False, "no manifest"
    m = json.load(open(mf))
    if not m.get("complete") or m.get("n_episodes") != n_expected or bool(m.get("dry_run")) != dry:
        return False, "manifest incomplete or for another mode"
    for name, h in m["files"].items():
        if not (d / name).exists() or PB.sha256(d / name) != h:
            return False, f"sha256 mismatch {name}"
    return True, f"{len(m['files'])} files verified"


def unit_specs(S: Session, u: dict, models: dict) -> list[dict]:
    base = {k: u.get(k) for k in ("unit", "label", "kind", "mode", "train_seed", "scenario", "density", "ctrl",
                                   "block")}
    if u["kind"] == "rl":
        m = u["model"]
        if m["source"] == "v3_train":
            mm = models[m["run"]]
            base["model_file"] = S.blob_model_push(mm["model_path"], mm["model_sha256"])
        else:
            base["model_file"] = S.blob_model(m["model_path"], m["model_sha256"])
    if u["block"] == "validation":
        v = S.jobs["eval"]["validation"]
        return [S.spec({**base, "density": d, "scenario": v["scenario"]}, s, w)
                for d in v["densities"] for s in v["seeds"] for w in v["windows"]]
    return [S.spec(base, s, w) for s in S.eval_seeds for w in S.windows]


def blob_model_push(self, path_rel: str, sha: str) -> str:
    """A v3 model from the push-branch worktree (synced), sha256-checked."""
    src = self.repo.wt / path_rel
    dest = self.work / "models" / path_rel
    if not dest.exists() or V.PE.file_sha256(dest) != sha:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    h = V.PE.file_sha256(dest)
    if h != sha:
        raise RuntimeError(f"model sha256 mismatch {path_rel}: {h} != {sha}")
    return str(dest)


Session.blob_model_push = blob_model_push


def write_fx_gz(path: Path, items):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["tag", "seed", "window", "phase", "start", "actuated_s", "end", "extensions"])
    for tag, seed, window, fx in items:
        for g in fx:
            w.writerow([tag, seed, window, g["phase"], g["start"], g["actuated_s"], g["end"], g["extensions"]])
    with open(path, "wb") as fo, gzip.GzipFile(fileobj=fo, mode="wb", mtime=0) as gz:
        gz.write(buf.getvalue().encode())


def eval_stage(S: Session, status: Path) -> int:
    a, logf, ev = S.a, S.logf, S.jobs["eval"]
    models = frozen_v3_models(S)
    if models is None:
        return 3
    units = ev["units"]
    if a.dry_run and a.dry_run_units:
        keep = a.dry_run_units.split(",")
        units = [u for u in units if u["unit"] in keep]
    if a.dry_run and a.train_seeds:
        units = [u for u in units if u.get("model", {}).get("source") != "v3_train" or u["model"]["run"] in models]
    mine = [u for i, u in enumerate(units) if i % a.lanes == a.lane]
    n_eval = len(S.eval_seeds) * len(S.windows)
    n_val = ev["validation_episodes_per_unit"]
    st = {"stage": "v3eval", "lane": a.lane, "lanes": a.lanes, "branch": a.push_branch, "dry_run": a.dry_run,
          "cpu_check": S.cpu, "assigned": len(mine), "already_complete": [], "completed_now": [], "failed": [],
          "deferred": [], "discarded": [], "unit_seconds": {}, "session_stamp": S.stamp, "budget_h": a.budget_h,
          "margin_min": a.margin_min, "parallel": a.parallel}
    pending = []
    for u in mine:
        n_exp = n_val if u["block"] == "validation" else n_eval
        ok, why = unit_complete(S.repo.wt, f"{ev['out_rel']}/{u['unit']}", n_exp, a.dry_run)
        (st["already_complete"].append(u["unit"]) if ok else pending.append(u))
        log(f"{u['unit']}: {'complete (' + why + '), skipped' if ok else 'to run (' + why + ')'}", logf)
    seen = {}

    def key(u):
        return ("val" if u["block"] == "validation" else u["density"], u["kind"])

    def expected_s(u):
        k = key(u)
        return seen.get(k, PRIOR_UNIT_S[k[0]] * (4 / a.parallel)
                        * (n_eval / 40 if u["block"] != "validation" else 1.0))

    def save_status():
        st["elapsed_h"] = round(S.elapsed_h(), 3)
        PCK.jdump(st, status)

    hard_h = a.budget_h - a.hard_stop_min / 60
    for i, u in enumerate(pending):
        exp_h = expected_s(u) / 3600
        if S.elapsed_h() + exp_h + a.margin_min / 60 >= a.budget_h:
            log(f"budget: elapsed {S.elapsed_h():.2f} h + expected {exp_h:.2f} h + margin; deferring "
                f"{len(pending) - i} unit(s)", logf)
            st["deferred"] += [x["unit"] for x in pending[i:]]
            break
        specs = unit_specs(S, u, models)
        S.prepare_demand(specs)
        ud = S.work / "units" / u["unit"]
        shutil.rmtree(ud, ignore_errors=True)
        t0 = time.time()
        res, failed, killed = run_pool(a, logf, specs, ud, stop_fn=lambda: S.elapsed_h() >= hard_h)
        wall = round(time.time() - t0, 1)
        if killed:
            st["discarded"].append(u["unit"])
            st["deferred"] += [x["unit"] for x in pending[i + 1:]]
            log(f"hard stop at {S.elapsed_h():.2f} h: discarded {u['unit']}", logf)
            shutil.rmtree(ud, ignore_errors=True)
            break
        if failed or len(res) != len(specs):
            st["failed"].append({"unit": u["unit"], "failed": failed})
            log(f"unit FAILED {u['unit']}: {len(res)}/{len(specs)}", logf)
            continue
        seen[key(u)] = max(seen.get(key(u), 0), wall)
        st["unit_seconds"][u["unit"]] = wall
        try:
            push_unit(S, u, specs, res, wall, models)
            st["completed_now"].append(u["unit"])
            shutil.rmtree(ud, ignore_errors=True)
        except Exception as e:                            # noqa: BLE001
            st["failed"].append({"unit": u["unit"], "error": f"package/push: {e}"})
            log(f"FAILED to push {u['unit']}: {e}", logf)
        save_status()
    save_status()
    push_status(S, status, "v3eval")
    log(f"lane {a.lane}/{a.lanes} v3eval end: completed now {len(st['completed_now'])}, already "
        f"{len(st['already_complete'])}, deferred {len(st['deferred'])}, failed {len(st['failed'])}, "
        f"discarded {len(st['discarded'])}", logf)
    return 1 if st["failed"] else 0


def push_unit(S: Session, u: dict, specs, res, wall, models):
    rel = f"{S.jobs['eval']['out_rel']}/{u['unit']}"
    S.repo.sync()
    d = S.repo.wt / rel
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    rows = [res[s["tag"]]["row"] for s in specs]
    PCK.write_csv(d / "episodes.csv", rows)
    PCK.write_greens_gz(d / "greens.csv.gz", [(s["tag"], s["seed"], s["window"], res[s["tag"]]["greens"]) for s in specs])
    if u["mode"] == "v3":
        write_fx_gz(d / "forced_greens.csv.gz", [(s["tag"], s["seed"], s["window"], res[s["tag"]]["fx"]) for s in specs])
    m = u.get("model", {})
    msha = models[m["run"]]["model_sha256"] if m.get("source") == "v3_train" else m.get("model_sha256")
    man = {"unit": u["unit"], "complete": True, "exploratory": True, "dry_run": S.a.dry_run,
           "note": "DRY RUN, NOT FOR ANALYSIS" if S.a.dry_run else "v3 exploratory unit (Amendment 5)",
           "n_episodes": len(rows), "block": u["block"],
           "seeds": sorted({s["seed"] for s in specs}), "windows": sorted({s["window"] for s in specs}),
           "label": u["label"], "kind": u["kind"], "mode": u["mode"], "scenario": u["scenario"],
           "density": u["density"], "ctrl": u.get("ctrl"), "model": m, "model_sha256": msha,
           "cpu": (S.cpu or {}).get("cpu"), "cpu_check": S.cpu, "lane": S.a.lane, "lanes": S.a.lanes,
           "session_stamp": S.stamp, "wall_s": wall, "code_head": S.env.get("git_head"), "jobs_sha256": S.jobs_sha,
           "files": {p.name: PB.sha256(p) for p in sorted(d.iterdir())}}
    PCK.jdump(man, d / "MANIFEST.json")
    S.repo.commit_push([rel], f"v3 unit {u['unit']} complete{' (DRY RUN)' if S.a.dry_run else ''}")
    log(f"done {u['unit']}: {len(rows)} episodes, gridlocks {sum(int(r['gridlock']) for r in rows)}, {wall} s", S.logf)


# ── main ────────────────────────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="v3 exploratory Kaggle runner (see module docstring)")
    ap.add_argument("--stage", choices=("v3train", "v3eval", "verify-only"), required=False)
    ap.add_argument("--lane", type=int, default=0)
    ap.add_argument("--lanes", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=int(os.environ.get("MAX_WORKERS", "4")))
    ap.add_argument("--budget-h", type=float, default=SESSION_H)
    ap.add_argument("--margin-min", type=float, default=30.0)
    ap.add_argument("--hard-stop-min", type=float, default=15.0)
    ap.add_argument("--ref-wait-min", type=float, default=45.0)
    ap.add_argument("--poll-s", type=float, default=None, help="default 30 (v3train) / 1 (episodes)")
    ap.add_argument("--work", default=os.environ.get("V3_WORK", "/kaggle/temp/v3"))
    ap.add_argument("--status-dir", default=None, help="default /kaggle/working/v3_<stage>_lane<k>")
    ap.add_argument("--push-branch", default="kaggle-runs")
    ap.add_argument("--sumo-home", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dry-run-allow-cpu", action="store_true", help="dry run only: bypass the CPU check (recorded)")
    ap.add_argument("--dry-run-seeds", default="101,102", help="dry run only: substitute evaluation seeds (< 10000)")
    ap.add_argument("--dry-run-units", default=None, help="dry run only: comma list of unit names")
    ap.add_argument("--train-seeds", default=None, help="dry run only: comma list of training seeds")
    ap.add_argument("--steps", type=int, default=None, help="dry run only (default: jobs_v3.json)")
    ap.add_argument("--ckpt-interval", type=int, default=None, help="dry run only (default: jobs_v3.json)")
    ap.add_argument("--gate-reference", default=None,
                    help="dry run only: a smoke reference JSON (v3train) used instead of the Kaggle one")
    # internal child modes
    ap.add_argument("--episode", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--out-dir", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--do-run", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--seed", type=int, default=None, help=argparse.SUPPRESS)
    ap.add_argument("--run-dir", default=None, help=argparse.SUPPRESS)
    a = ap.parse_args()

    if a.episode:
        return child_episode(a)
    if a.do_run:
        PC.setup_sumo(a.sumo_home)
        return do_run(a)
    if not a.stage:
        ap.error("--stage is required")
    jobs = json.load(open(V.JOBS_V3))
    if not a.dry_run:
        if a.dry_run_allow_cpu:
            sys.exit("--dry-run-allow-cpu is refused without --dry-run")
        if a.gate_reference or a.dry_run_units or a.train_seeds or a.steps or a.ckpt_interval:
            sys.exit("--gate-reference/--dry-run-units/--train-seeds/--steps/--ckpt-interval are dry-run only")
        if a.push_branch != "kaggle-runs":
            sys.exit("--push-branch is dry-run only")
        a.dry_run_seeds = None
    elif a.push_branch == "kaggle-runs":
        sys.exit("--dry-run must push to a branch other than kaggle-runs")
    a.steps = a.steps or jobs["train"]["steps"]
    a.ckpt_interval = a.ckpt_interval or jobs["train"]["ckpt_interval"]
    if a.poll_s is None:
        a.poll_s = 30.0 if a.stage == "v3train" else 1.0
    if not (a.lanes >= 1 and 0 <= a.lane < a.lanes):
        sys.exit("need --lanes >= 1 and 0 <= --lane < --lanes")
    if not 1 <= a.parallel <= 4:
        sys.exit("--parallel (MAX_WORKERS) must be 1..4")
    t0 = float(os.environ.get("SESSION_T0", time.time()))
    a._sumo = PC.setup_sumo(a.sumo_home)
    work = Path(a.work).resolve()
    (work / "tmp").mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(work / "tmp")
    a.work = str(work)
    sd = Path(a.status_dir or f"/kaggle/working/v3_{a.stage}_lane{a.lane}")
    sd.mkdir(parents=True, exist_ok=True)
    logf, status = sd / "lane.log", sd / "progress.json"
    log(f"v3 {a.stage} lane {a.lane}/{a.lanes} parallel {a.parallel} branch {a.push_branch}"
        f"{' DRY RUN' if a.dry_run else ''} (EXPLORATORY; elapsed at start {(time.time() - t0) / 3600:.2f} h)", logf)
    S = Session(a, logf, t0)
    S.repo.prepare()
    if not S.src.fetch():
        sys.exit(f"branch {MODELS_BRANCH} not found on the remote")
    rc = 0
    try:
        if not session_gate(S, a.stage):
            rc = 2
        elif a.stage == "v3train":
            rc = train_stage(S, status)
        elif a.stage == "v3eval":
            rc = eval_stage(S, status)
    finally:
        S.repo.close()
    wk = Path("/kaggle/working")
    nfiles = sum(1 for _ in wk.rglob("*")) if wk.exists() else sum(1 for _ in sd.rglob("*"))
    log(f"exit rc={rc}; {nfiles} file(s) in {wk if wk.exists() else sd}", logf)
    sys.exit(rc)


if __name__ == "__main__":
    main()

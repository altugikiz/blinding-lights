"""
phase_c_kaggle.py — sharded, resumable Phase C runner for Kaggle CPU notebooks (real-plan study,
rl/results/real_plan_study/phase_c/PHASE_C_PLAN.md; PREREGISTRATION Amendments 3, 3 addendum, 4 I).

Stages (one invocation = one session):
  --stage verify-only  session gate only (CPU + 4 health episodes), pushes the gate report.
  --stage select       gate, then the select stage of PHASE_C_PLAN §1.2 on validation/probe seeds
                       only (32 v2 models x 8 validation episodes, the 2 tuned baselines x 8, the
                       32 D10 probe re-runs); computes eligibility and candidates per arm and pushes
                       phase_c/select/{select_episodes.csv, probe.csv, SELECTION.json, SELECTION.md,
                       MANIFEST.json}. Must complete (pass) before any eval session.
  --stage eval --lane k --lanes N
                       gate, then the lane's work units from the FROZEN jobs.json (unit i of the
                       list goes to lane i % N). One unit = (controller, scenario, density) over
                       all evaluation seeds x windows (40 episodes); atomic per session; pushed as
                       phase_c/units/<unit>/{episodes.csv, greens.csv.gz, MANIFEST.json}; units
                       already complete on the push branch (manifest sha256 verified) are skipped.

Session gate (every stage, before any other episode):
  1. CPU: /proc/cpuinfo "model name" must equal "Intel(R) Xeon(R) CPU @ 2.20GHz"; otherwise a gate
     report with the CPU is pushed and the session exits (rc 2) without running anything.
  2. Health re-run: the 4 v2 health episodes of jobs.json["gate"] must equal, field by field, the
     rows of health_episodes.csv at kaggle-runs 831acc1 (sha256 checked). Mismatch -> report, rc 2.

Models are read from branch kaggle-runs (git objects, sha256 checked against jobs.json); outputs go
to --push-branch (kaggle-runs) under rl/results/real_plan_study/phase_c/. Pushes use
fetch-rebase-retry (phase_b_kaggle.PushRepo); the token is read from $GITHUB_TOKEN by a credential
helper at run time and is never printed, logged, written or stored in .git/config.
Scratch lives in --work (/kaggle/temp/phase_c); /kaggle/working only receives lane.log and
progress.json (far below the 400-file limit; the count is logged at exit).

Seeds: outside --dry-run the evaluation seeds come ONLY from the frozen jobs.json (sha256 must equal
pc_episode.FROZEN_JOBS_SHA256). --dry-run replaces them by --dry-run-seeds, and any seed >= 10000
raises (in the parent and again in every episode process). --dry-run also requires a push branch
other than kaggle-runs; --dry-run-allow-cpu (bypass the CPU check, recorded) and --gate-reference
(a Mac-reproduced health CSV) are refused without --dry-run.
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
PHASE_C_CODE = RL / "real_plan_study" / "phase_c"
for p in (str(HERE), str(PHASE_C_CODE), str(RL / "real_plan_study"), str(RL)):
    if p not in sys.path:
        sys.path.insert(0, p)
import platform_check as PC                      # noqa: E402
import phase_b_kaggle as PB                      # noqa: E402  (PushRepo, cpu_check, log, sha256)
import pc_episode as PE                          # noqa: E402

OUT_REL = "rl/results/real_plan_study/phase_c"
MODELS_BRANCH = "kaggle-runs"
FROZEN_BASELINES = RL / "results" / "real_plan_study" / "frozen_baselines.yaml"
SESSION_H = 12.0
PRIOR_EP_S = 4.59                                # Kaggle, 4 workers (platform check timing.json)
PRIOR_FACTOR = {"1x": 1.5, "1.5x": 2.0, "2x": 2.0, "2.5x": 2.5, "3x": 3.0}
IDENT = ("tag", "kind", "name", "density", "seed", "window")
log = PB.log


# ── small helpers ───────────────────────────────────────────────────────────────────────────────
def jdump(obj, path: Path):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1, default=str)
    os.replace(tmp, path)


def as_cell(v) -> str:
    """The string a value becomes in the health CSV (json round trip, then csv.DictWriter)."""
    v = json.loads(json.dumps(v, default=str))
    return "" if v is None else str(v)


def write_csv(path: Path, rows: list[dict]):
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def write_greens_gz(path: Path, items: list[tuple[str, int, str, list]]):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["tag", "seed", "window", "phase", "start", "dur", "end", "truncated"])
    for tag, seed, window, greens in items:
        for g in greens:
            w.writerow([tag, seed, window, g["phase"], g["start"], g["dur"], g["end"],
                        int(bool(g.get("truncated")))])
    with open(path, "wb") as fo, gzip.GzipFile(fileobj=fo, mode="wb", mtime=0) as gz:
        gz.write(buf.getvalue().encode())


def git_blob(repo: PB.PushRepo, rev_path: str, dest: Path) -> Path:
    r = subprocess.run(repo.g + ["cat-file", "blob", rev_path], cwd=str(REPO), env=repo.env,
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"git cat-file {rev_path} failed: {r.stderr.decode()[-200:]}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.stdout)
    return dest


# ── episode execution (one child process per episode, like the Phase B health stage) ───────────
def child_episode(a):
    PC.setup_sumo(a.sumo_home)
    spec = json.loads(a.episode)
    PE.redirect_demand(spec["work"])
    row, greens = PE.run_spec(spec, spec.get("model_file"), spec["dry_run"], spec["jobs_path"])
    out = Path(a.out_dir) / f"{spec['tag']}.json"
    jdump({"row": row, "greens": greens}, out)


class EpisodePool:
    """Runs episode specs as child processes, at most `parallel` at a time. Kills everything when
    `stop_fn()` becomes true (hard stop); returns {tag: result} for the completed ones."""

    def __init__(self, a, logf: Path):
        self.a, self.logf = a, logf

    def run(self, specs: list[dict], out_dir: Path, stop_fn=lambda: False):
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "logs").mkdir(exist_ok=True)
        todo = [s for s in specs if not (out_dir / f"{s['tag']}.json").exists()]
        running, failed, killed = {}, [], False
        pids = Path(self.a.work) / "pids.txt"
        while todo or running:
            while todo and len(running) < self.a.parallel and not killed:
                s = todo.pop(0)
                cmd = [sys.executable, str(Path(__file__).resolve()), "--episode", json.dumps(s),
                       "--out-dir", str(out_dir)] + (["--sumo-home", self.a.sumo_home] if self.a.sumo_home else [])
                lg = open(out_dir / "logs" / f"{s['tag']}.log", "w")
                p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(HERE),
                                     env=dict(os.environ, TMPDIR=str(Path(self.a.work) / "tmp")),
                                     start_new_session=True)
                with open(pids, "a") as f:
                    f.write(f"{p.pid} {s['tag']}\n")
                running[s["tag"]] = (p, lg)
            time.sleep(self.a.poll_s)
            for tag in list(running):
                p, lg = running[tag]
                rc = p.poll()
                if rc is None:
                    continue
                lg.close()
                del running[tag]
                if rc != 0 or not (out_dir / f"{tag}.json").exists():
                    failed.append({"tag": tag, "rc": rc})
                    log(f"episode FAILED {tag} rc={rc} (log {out_dir / 'logs' / (tag + '.log')})", self.logf)
            if running and stop_fn():
                for tag, (p, lg) in running.items():
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait(); lg.close()
                running, todo, killed = {}, [], True
        res = {s["tag"]: json.load(open(out_dir / f"{s['tag']}.json"))
               for s in specs if (out_dir / f"{s['tag']}.json").exists()}
        return res, failed, killed


# ── session context ─────────────────────────────────────────────────────────────────────────────
class Session:
    def __init__(self, a, logf: Path, t0: float):
        self.a, self.logf, self.t0 = a, logf, t0
        self.work = Path(a.work)
        self.stamp = time.strftime("%Y%m%d-%H%M%S")
        self.jobs_path = PE.JOBS_JSON
        self.jobs_sha = PE.file_sha256(self.jobs_path)
        if not a.dry_run and self.jobs_sha != PE.FROZEN_JOBS_SHA256:
            raise SystemExit(f"jobs.json sha256 {self.jobs_sha} != frozen {PE.FROZEN_JOBS_SHA256}")
        self.jobs = json.load(open(self.jobs_path, encoding="utf-8"))
        if a.dry_run:
            self.eval_seeds = [int(s) for s in a.dry_run_seeds.split(",")]
            for s in self.eval_seeds:
                PE.check_seed(s, dry_run=True)            # any seed >= 10000 raises
        else:
            self.eval_seeds = PE.frozen_eval_seeds(self.jobs_path)
        self.windows = list(self.jobs["windows"])
        self.repo = PB.PushRepo(a.push_branch, self.work / "push_wt", logf, a.dry_run)
        self.src = PB.PushRepo(MODELS_BRANCH, self.work / "unused_wt", logf, a.dry_run)
        self.pool = EpisodePool(a, logf)
        self.env = PC.env_info(a._sumo)
        self.cpu = None

    def elapsed_h(self) -> float:
        return (time.time() - self.t0) / 3600

    def spec(self, base: dict, seed: int, window: str) -> dict:
        tag = PE.episode_tag(base["label"], base["scenario"], base["density"], seed, window)
        return {**base, "seed": int(seed), "window": window, "tag": tag, "dry_run": bool(self.a.dry_run),
                "jobs_path": str(self.jobs_path), "work": str(self.work)}

    def prepare_demand(self, specs: list[dict]):
        """Sequentially, before a parallel batch (no write races); seeds checked first."""
        PE.redirect_demand(self.work)
        for s in specs:
            PE.check_seed(s["seed"], self.a.dry_run, self.jobs_path)
            PE.demand_path(s["scenario"], s["density"], s["seed"])

    def model_file(self, path_rel: str, sha: str) -> str:
        dest = self.work / "models" / path_rel
        if not dest.exists() or PE.file_sha256(dest) != sha:
            git_blob(self.src, f"origin/{MODELS_BRANCH}:{path_rel}", dest)
        h = PE.file_sha256(dest)
        if h != sha:
            raise RuntimeError(f"model sha256 mismatch {path_rel}: {h} != {sha}")
        return str(dest)

    def push_report(self, sub: str, name: str, obj: dict, msg: str):
        self.repo.sync()
        d = self.repo.wt / OUT_REL / sub
        d.mkdir(parents=True, exist_ok=True)
        jdump(obj, d / name)
        return self.repo.commit_push([f"{OUT_REL}/{sub}/{name}"], msg)

    # ── gate ────────────────────────────────────────────────────────────────────────────────────
    def gate(self) -> bool:
        a = self.a
        cc = PB.cpu_check(a, self.logf)
        self.cpu = cc
        gname = f"gate_{a.stage}_lane{a.lane}of{a.lanes}_{self.stamp}.json"
        rep = {"stage": a.stage, "lane": a.lane, "lanes": a.lanes, "cpu_check": cc, "dry_run": a.dry_run,
               "jobs_sha256": self.jobs_sha, "env": self.env, "session_stamp": self.stamp}
        if not cc["pass"]:
            rep.update({"pass": False, "failed_at": "cpu"})
            self.push_report("gates", gname, rep, f"phase C gate {a.stage} lane {a.lane}/{a.lanes}: FAIL (CPU {cc['cpu']})")
            return False
        g = self.jobs["gate"]
        hdest = self.work / "gate" / "health_episodes_831acc1.csv"
        git_blob(self.src, f"{g['health_commit']}:{g['health_csv']}", hdest)
        hsha = PE.file_sha256(hdest)
        rep["kaggle_health_csv_sha256"] = hsha
        if hsha != g["health_csv_sha256"]:
            rep.update({"pass": False, "failed_at": "health csv sha256"})
            self.push_report("gates", gname, rep, f"phase C gate {a.stage} lane {a.lane}/{a.lanes}: FAIL (health csv hash)")
            return False
        kaggle_rows = {r["tag"]: r for r in csv.DictReader(open(hdest))}
        if a.gate_reference:
            ref_rows = {r["tag"]: r for r in csv.DictReader(open(a.gate_reference))}
            rep["reference"] = f"{a.gate_reference} (dry run: Mac-reproduced health episodes)"
        else:
            ref_rows, rep["reference"] = kaggle_rows, f"kaggle-runs {g['health_commit']}:{g['health_csv']}"
        specs = []
        for e in g["episodes"]:
            if e["kind"] == "rl":
                arm, s = e["name"].split("_")
                path = f"rl/results/real_plan_study/phase_b_v2/{e['name']}/final.zip"
                sha = next(m["model_sha256"] for m in self.jobs["select_stage"]["models"] if m["name"] == e["name"])
                base = {"kind": "rl", "label": f"gate_v2_{e['name']}", "design": "v2", "arm": arm,
                        "train_seed": int(s), "scenario": "main", "density": e["density"],
                        "model_file": self.model_file(path, sha), "health_tag": f"{e['name']}_{e['density']}_{e['seed']}"}
            else:
                base = {"kind": "baseline", "label": f"gate_{e['name'].replace(':', '-')}", "design": "v2",
                        "ctrl": e["name"], "scenario": "main", "density": e["density"],
                        "health_tag": f"{e['name'].replace(':', '-')}_{e['density']}_{e['seed']}"}
            specs.append(self.spec(base, e["seed"], e["window"]))
        self.prepare_demand(specs)
        gd = self.work / "gate" / self.stamp
        t0 = time.time()
        res, failed, _ = self.pool.run(specs, gd)
        rep["gate_seconds"] = round(time.time() - t0, 1)
        eps, ok_all, ok_kaggle = [], True, True
        for s in specs:
            r = res.get(s["tag"])
            ref, kag = ref_rows.get(s["health_tag"]), kaggle_rows.get(s["health_tag"])
            if r is None or ref is None:
                eps.append({"health_tag": s["health_tag"], "ran": r is not None, "reference_row": ref is not None})
                ok_all = False
                continue
            row = r["row"]
            diffs = {c: [ref[c], as_cell(row.get(c))] for c in ref if c not in IDENT and ref[c] != as_cell(row.get(c))}
            kd = {c: [kag[c], as_cell(row.get(c))] for c in kag if c not in IDENT and kag[c] != as_cell(row.get(c))}
            ok_all &= not diffs
            ok_kaggle &= not kd
            eps.append({"health_tag": s["health_tag"], "fields_compared": sum(1 for c in ref if c not in IDENT),
                        "equal": not diffs, "diffs": diffs, "equal_to_kaggle_831acc1": not kd,
                        "diffs_vs_kaggle": kd if a.gate_reference else None})
        rep.update({"episodes": eps, "failed_episodes": failed, "pass": bool(ok_all and not failed)})
        if a.gate_reference:
            rep["info_equal_to_kaggle_831acc1"] = ok_kaggle
        self.push_report("gates", gname, rep, f"phase C gate {a.stage} lane {a.lane}/{a.lanes}: "
                                              f"{'PASS' if rep['pass'] else 'FAIL'}")
        log(f"gate {'PASS' if rep['pass'] else 'FAIL'}: {sum(1 for e in eps if e.get('equal'))}/{len(specs)} "
            f"episodes equal ({rep['gate_seconds']} s)", self.logf)
        shutil.rmtree(gd, ignore_errors=True)
        return rep["pass"]


# ── select stage (PHASE_C_PLAN §1.2) ────────────────────────────────────────────────────────────
def frozen_baseline_means() -> dict:
    import yaml
    y = yaml.safe_load(open(FROZEN_BASELINES, encoding="utf-8"))
    return {v["spec"]: {"car": float(v["validation_mean_car_delay_s"]),
                        "tram": float(v["validation_mean_tram_delay_s"]),
                        "gridlocks": int(v["validation_gridlocks"])} for v in y.values()}


def select_stage(S: Session) -> int:
    import pc_select as SEL
    a, logf = S.a, S.logf
    sel_rel = f"{OUT_REL}/select"
    if (S.repo.wt / sel_rel / "SELECTION.json").exists():
        prev = json.load(open(S.repo.wt / sel_rel / "SELECTION.json"))
        log(f"select: SELECTION.json already on {a.push_branch} (pass {prev.get('pass')}); nothing to do", logf)
        return 0 if prev.get("pass") else 2
    st = S.jobs["select_stage"]
    v = st["validation"]
    models = st["models"]
    if a.dry_run and a.dry_run_models:
        keep = set(a.dry_run_models.split(","))
        models = [m for m in models if m["name"] in keep]
    specs = []
    for m in models:
        mf = S.model_file(m["model_path"], m["model_sha256"])
        for d in v["densities"]:
            base = {"kind": "rl", "label": f"val_v2_{m['name']}", "unit": m["name"], "design": "v2",
                    "arm": m["arm"], "train_seed": m["train_seed"], "scenario": v["scenario"],
                    "density": d, "model_file": mf, "block": "validation"}
            specs += [S.spec(base, s, w) for s in v["seeds"] for w in v["windows"]]
        cp = st["collapse_probe"]
        if not a.dry_run:          # dry run: the probe seed 1 100 005 is >= 10000 and is refused
            specs.append(S.spec({"kind": "rl", "label": f"probe_v2_{m['name']}", "unit": m["name"],
                                 "design": "v2", "arm": m["arm"], "train_seed": m["train_seed"],
                                 "scenario": cp["scenario"], "density": cp["density"], "model_file": mf,
                                 "block": "probe"}, cp["seed"], cp["window"]))
    for b in st["baselines"]:
        for d in v["densities"]:
            base = {"kind": "baseline", "label": f"val_{b.replace(':', '-')}", "unit": b, "design": "v2",
                    "ctrl": b, "scenario": v["scenario"], "density": d, "block": "validation"}
            specs += [S.spec(base, s, w) for s in v["seeds"] for w in v["windows"]]
    for s in specs:
        if s["seed"] in PE.PREREG_EVAL_SEEDS:
            raise PE.SeedError("select stage must not use evaluation seeds")
    S.prepare_demand(specs)
    log(f"select: {len(specs)} episodes ({len(models)} models), {a.parallel} workers", logf)
    t0 = time.time()
    res, failed, _ = S.pool.run(specs, S.work / "select")
    wall = round(time.time() - t0, 1)
    if failed or len(res) != len(specs):
        log(f"select: {len(res)}/{len(specs)} episodes complete; failed {failed}", logf)
        return 1
    rows = {s["tag"]: {**{k: s[k] for k in ("block", "unit")}, **res[s["tag"]]["row"]} for s in specs}
    reasons = []
    # D10 probe reproducibility + alternation flag
    probe_rows, stored = [], {}
    for m in models:
        rid = m["name"]
        man = json.loads(subprocess.run(S.src.g + ["cat-file", "blob",
                         f"origin/{MODELS_BRANCH}:rl/results/real_plan_study/phase_b_v2/{rid}/MANIFEST.json"],
                         cwd=str(REPO), env=S.src.env, capture_output=True, check=True).stdout)
        cf = git_blob(S.src, f"origin/{MODELS_BRANCH}:rl/results/real_plan_study/phase_b_v2/{rid}/collapse.csv",
                      S.work / "collapse" / f"{rid}.csv")
        if PE.file_sha256(cf) != man["files"]["collapse.csv"]:
            raise RuntimeError(f"collapse.csv sha256 mismatch {rid}")
        fin = next(r for r in csv.DictReader(open(cf)) if r["checkpoint"] == "final.zip")
        stored[rid] = fin
        pr = next((r for r in rows.values() if r["block"] == "probe" and r["unit"] == rid), None)
        if pr is None:                                    # dry run only
            probe_rows.append({"model": rid, "stored_collapsed": fin["collapsed"],
                               "alternation_share": "unknown (dry run: probe seed >= 10000 refused)",
                               "alternation_like": "", "equal_to_stored": "not run (dry-run seed guard)"})
            continue
        mine = SEL.probe_from_row(pr)
        diffs = SEL.probe_diffs(fin, mine, as_cell)
        alt = SEL.alternation_share(int(pr["first_decisions_hold_valid"]), int(pr["first_decision_switches"]))
        probe_rows.append({"model": rid, **mine, "first_decisions_hold_valid": pr["first_decisions_hold_valid"],
                           "first_decision_switches": pr["first_decision_switches"],
                           "alternation_share": round(alt, 4) if alt is not None else "",
                           "alternation_like": int(alt is not None and alt >= SEL.ALT_THRESHOLD),
                           "stored_collapsed": fin["collapsed"], "equal_to_stored": int(not diffs),
                           "diffs": json.dumps(diffs) if diffs else ""})
        if diffs:
            reasons.append(f"probe re-run of {rid} differs from stored collapse.csv: {diffs}")
    # baselines vs frozen_baselines.yaml
    fz = frozen_baseline_means()
    bas = []
    for b in st["baselines"]:
        vs = SEL.validation_summary([r for r in rows.values() if r["block"] == "validation" and r["unit"] == b])
        bas.append({"name": b, **vs})
        f = fz[b]
        if abs(vs["car"] - f["car"]) > 5e-4 or abs(vs["tram"] - f["tram"]) > 5e-4 or vs["gridlocks"] != f["gridlocks"]:
            reasons.append(f"baseline {b} validation means {vs['car']:.4f}/{vs['tram']:.4f}/{vs['gridlocks']} "
                           f"!= frozen {f['car']}/{f['tram']}/{f['gridlocks']}")
    arms = {}
    for arm in ("eps", "faithful"):
        ms = []
        for m in [x for x in models if x["arm"] == arm]:
            vs = SEL.validation_summary([r for r in rows.values() if r["block"] == "validation" and r["unit"] == m["name"]])
            pr = next(p for p in probe_rows if p["model"] == m["name"])
            ms.append({"name": m["name"], **vs, "collapsed": int(stored[m["name"]]["collapsed"]),
                       "collapsed_source": "phase_b_v2 collapse.csv final.zip (Amendment 4 corrigendum 2)",
                       "alternation_like": pr["alternation_like"], "alternation_share": pr["alternation_share"]})
        arms[arm] = SEL.select_arm(ms, [{"name": b["name"], "car": b["car"], "tram": b["tram"]} for b in bas])
    sel = {"pass": not reasons, "reasons": reasons, "dry_run": a.dry_run,
           "note": "DRY RUN, NOT FOR ANALYSIS" if a.dry_run else "Phase C select stage (validation seeds only)",
           "rule": "PHASE_C_PLAN.md §1.1", "baselines": bas, "arms": arms,
           "primary_arm": "eps", "k_primary": arms["eps"]["k"], "candidates_primary": arms["eps"]["candidates"],
           "probe_check": ("not run (dry run: probe seed 1 100 005 >= 10000 refused by the dry-run seed guard)"
                           if a.dry_run else "re-run of every final model, compared with collapse.csv"),
           "cpu_check": S.cpu, "session_stamp": S.stamp, "code_head": S.env.get("git_head"),
           "jobs_sha256": S.jobs_sha, "episodes": len(specs), "wall_s": wall}
    S.repo.sync()
    out = S.repo.wt / sel_rel
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "select_episodes.csv", [r for r in rows.values() if r["block"] == "validation"])
    write_csv(out / "probe.csv", probe_rows)
    jdump(sel, out / "SELECTION.json")
    (out / "SELECTION.md").write_text(selection_md(sel), newline="\n")
    man = {"stage": "select", "complete": True, "cpu": S.cpu.get("cpu"), "files": {p.name: PB.sha256(p)
           for p in sorted(out.iterdir()) if p.name != "MANIFEST.json"}}
    jdump(man, out / "MANIFEST.json")
    S.repo.commit_push([sel_rel], f"phase C select stage: {'PASS' if sel['pass'] else 'FAIL'}"
                                  f"{' (DRY RUN)' if a.dry_run else ''}, k_eps={arms['eps']['k']}, "
                                  f"k_faithful={arms['faithful']['k']}")
    log(f"select: pass={sel['pass']} k_eps={arms['eps']['k']} {arms['eps']['candidates']} "
        f"k_faithful={arms['faithful']['k']} ({wall} s)", logf)
    shutil.rmtree(S.work / "select", ignore_errors=True)
    return 0 if sel["pass"] else 2


def selection_md(sel: dict) -> str:
    L = [f"# Phase C select stage — {sel['note']}", "",
         f"Rule: {sel['rule']} (PREREGISTRATION §4a → PROTOCOL_ALLRED_B + addendum §1–§7; Amendment 2 c; "
         f"Amendment 4 corrigendum 2). CPU `{(sel['cpu_check'] or {}).get('cpu')}`. Validation seeds only. "
         "PROVISIONAL demand and network.", "",
         f"**Checks:** {'PASS' if sel['pass'] else 'FAIL: ' + '; '.join(sel['reasons'])}", "",
         "| baseline | car E3 | tram | gridlocks | collisions | teleports |", "|---|---|---|---|---|---|"]
    for b in sel["baselines"]:
        L.append(f"| {b['name']} | {b['car']:.3f} | {b['tram']:.3f} | {b['gridlocks']} | {b['collisions']} | {b['teleports']} |")
    for arm, r in sel["arms"].items():
        L += ["", f"## arm {arm} ({'PRIMARY' if arm == 'eps' else 'secondary, descriptive'}): "
                  f"eligible {r['n_eligible']}, non-dominated {r['n_non_dominated']}, **k = {r['k']}** "
                  f"candidates {r['candidates']}", "",
              "| model | car E3 | tram | gridlocks | coll | tele | collapsed | alternation-like (share) | eligible | non-dominated | candidate | dominated by |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for m in r["models"]:
            L.append(f"| {m['name']} | {m['car']:.3f} | {m['tram']:.3f} | {m['gridlocks']} | {m['collisions']} | "
                     f"{m['teleports']} | {m['collapsed']} | {m['alternation_like']} ({m['alternation_share']}) | "
                     f"{m['eligible']} | {m['non_dominated']} | {m['candidate']} | {m['dominated_by']} |")
    if sel["k_primary"] == 0:
        L += ["", "**Primary arm: no eligible RL candidate** (§4a; RL failure criterion (i), §11). "
                  "The evaluation still runs for every controller."]
    return "\n".join(L) + "\n"


# ── eval stage ──────────────────────────────────────────────────────────────────────────────────
def unit_complete(wt: Path, unit: str, n_expected: int, dry: bool) -> tuple[bool, str]:
    d = wt / OUT_REL / "units" / unit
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


def eval_stage(S: Session, status: Path) -> int:
    a, logf = S.a, S.logf
    sj = S.repo.wt / OUT_REL / "select" / "SELECTION.json"
    if not sj.exists() or not json.load(open(sj)).get("pass"):
        log("eval refused: no passed select stage (phase_c/select/SELECTION.json) on the push branch", logf)
        return 3
    units = S.jobs["units"]
    if a.dry_run and a.dry_run_units:
        keep = a.dry_run_units.split(",")
        units = [u for u in units if u["unit"] in keep]
    mine = [u for i, u in enumerate(units) if i % a.lanes == a.lane]
    n_exp = len(S.eval_seeds) * len(S.windows)
    st = {"stage": "eval", "lane": a.lane, "lanes": a.lanes, "branch": a.push_branch, "dry_run": a.dry_run,
          "cpu_check": S.cpu, "assigned": len(mine), "already_complete": [], "completed_now": [],
          "failed": [], "deferred": [], "discarded": [], "unit_seconds": {}, "session_stamp": S.stamp,
          "budget_h": a.budget_h, "margin_min": a.margin_min}
    pending = []
    for u in mine:
        ok, why = unit_complete(S.repo.wt, u["unit"], n_exp, a.dry_run)
        (st["already_complete"].append(u["unit"]) if ok else pending.append(u))
        log(f"{u['unit']}: {'complete (' + why + '), skipped' if ok else 'to run (' + why + ')'}", logf)
    seen_s = {}                                           # density -> max observed unit seconds

    def expected_s(d):
        return seen_s.get(d, len(S.eval_seeds) * len(S.windows) * PRIOR_EP_S * PRIOR_FACTOR.get(d, 3.0)
                          * (4 / a.parallel))

    def save_status():
        st["elapsed_h"] = round(S.elapsed_h(), 3)
        jdump(st, status)

    hard_h = a.budget_h - a.hard_stop_min / 60
    for i, u in enumerate(pending):
        exp_h = expected_s(u["density"]) / 3600
        if S.elapsed_h() + exp_h + a.margin_min / 60 >= a.budget_h:
            log(f"budget: elapsed {S.elapsed_h():.2f} h + expected {exp_h:.2f} h + margin; deferring "
                f"{len(pending) - i} unit(s)", logf)
            st["deferred"] += [x["unit"] for x in pending[i:]]
            break
        base = {k: u.get(k) for k in ("unit", "label", "kind", "design", "arm", "train_seed", "scenario",
                                      "density", "ctrl")}
        if u["kind"] == "rl":
            base["model_file"] = S.model_file(u["model_path"], u["model_sha256"])
        specs = [S.spec(base, s, w) for s in S.eval_seeds for w in S.windows]
        S.prepare_demand(specs)
        t0 = time.time()
        ud = S.work / "units" / u["unit"]
        shutil.rmtree(ud, ignore_errors=True)            # incomplete earlier attempt: from scratch
        res, failed, killed = S.pool.run(specs, ud, stop_fn=lambda: S.elapsed_h() >= hard_h)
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
        seen_s[u["density"]] = max(seen_s.get(u["density"], 0), wall)
        st["unit_seconds"][u["unit"]] = wall
        try:
            push_unit(S, u, specs, res, wall)
            st["completed_now"].append(u["unit"])
            shutil.rmtree(ud, ignore_errors=True)
        except Exception as e:                            # noqa: BLE001
            st["failed"].append({"unit": u["unit"], "error": f"package/push: {e}"})
            log(f"FAILED to push {u['unit']}: {e}", logf)
        save_status()
    save_status()
    try:
        S.repo.sync()
        d = S.repo.wt / OUT_REL / "lanes"
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(status, d / f"lane{a.lane}of{a.lanes}_{S.stamp}.json")
        S.repo.commit_push([f"{OUT_REL}/lanes/lane{a.lane}of{a.lanes}_{S.stamp}.json"],
                           f"phase C lane {a.lane}/{a.lanes} status {S.stamp}")
    except Exception as e:                                # noqa: BLE001  (status push is best effort)
        log(f"status push failed: {e}", logf)
    log(f"lane {a.lane}/{a.lanes} end: completed now {len(st['completed_now'])}, already "
        f"{len(st['already_complete'])}, deferred {len(st['deferred'])}, failed {len(st['failed'])}, "
        f"discarded {len(st['discarded'])}", logf)
    return 1 if st["failed"] else 0


def push_unit(S: Session, u: dict, specs: list[dict], res: dict, wall: float):
    S.repo.sync()
    d = S.repo.wt / OUT_REL / "units" / u["unit"]
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    rows = [res[s["tag"]]["row"] for s in specs]
    write_csv(d / "episodes.csv", rows)
    write_greens_gz(d / "greens.csv.gz", [(s["tag"], s["seed"], s["window"], res[s["tag"]]["greens"]) for s in specs])
    man = {"unit": u["unit"], "complete": True, "dry_run": S.a.dry_run,
           "note": "DRY RUN, NOT FOR ANALYSIS" if S.a.dry_run else "Phase C evaluation unit",
           "n_episodes": len(rows), "seeds": S.eval_seeds, "windows": S.windows,
           "label": u["label"], "kind": u["kind"], "design": u["design"], "scenario": u["scenario"],
           "density": u["density"], "model_path": u.get("model_path"), "model_sha256": u.get("model_sha256"),
           "ctrl": u.get("ctrl"), "cpu": (S.cpu or {}).get("cpu"), "cpu_check": S.cpu,
           "lane": S.a.lane, "lanes": S.a.lanes, "session_stamp": S.stamp, "wall_s": wall,
           "code_head": S.env.get("git_head"), "jobs_sha256": S.jobs_sha,
           "files": {p.name: PB.sha256(p) for p in sorted(d.iterdir())}}
    jdump(man, d / "MANIFEST.json")
    S.repo.commit_push([f"{OUT_REL}/units/{u['unit']}"],
                       f"phase C unit {u['unit']} complete{' (DRY RUN)' if S.a.dry_run else ''}")
    log(f"done {u['unit']}: {len(rows)} episodes, gridlocks {sum(int(r['gridlock']) for r in rows)}, {wall} s", S.logf)


# ── main ────────────────────────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="Phase C Kaggle runner (see module docstring)")
    ap.add_argument("--stage", choices=("select", "eval", "verify-only"), default="eval")
    ap.add_argument("--lane", type=int, default=0)
    ap.add_argument("--lanes", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=int(os.environ.get("MAX_WORKERS", "4")))
    ap.add_argument("--budget-h", type=float, default=SESSION_H)
    ap.add_argument("--margin-min", type=float, default=30.0)
    ap.add_argument("--hard-stop-min", type=float, default=15.0)
    ap.add_argument("--poll-s", type=float, default=1.0)
    ap.add_argument("--work", default=os.environ.get("PC_WORK", "/kaggle/temp/phase_c"))
    ap.add_argument("--status-dir", default=None, help="default /kaggle/working/phase_c_<stage>_lane<k>")
    ap.add_argument("--push-branch", default="kaggle-runs")
    ap.add_argument("--sumo-home", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dry-run-allow-cpu", action="store_true", help="dry run only: bypass the CPU check (recorded)")
    ap.add_argument("--dry-run-seeds", default="101,102", help="dry run only: substitute evaluation seeds (< 10000)")
    ap.add_argument("--dry-run-units", default=None, help="dry run only: comma list of unit names")
    ap.add_argument("--dry-run-models", default=None, help="dry run only: comma list of v2 models for --stage select")
    ap.add_argument("--gate-reference", default=None, help="dry run only: health-format CSV reproduced on this machine")
    ap.add_argument("--episode", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--out-dir", default=None, help=argparse.SUPPRESS)
    a = ap.parse_args()

    if a.episode:
        return child_episode(a)
    if not a.dry_run:
        if a.dry_run_allow_cpu:
            sys.exit("--dry-run-allow-cpu is refused without --dry-run")
        if a.gate_reference or a.dry_run_units or a.dry_run_models:
            sys.exit("--gate-reference/--dry-run-units/--dry-run-models are dry-run only")
        if a.push_branch != "kaggle-runs":
            sys.exit("--push-branch is dry-run only")
        a.dry_run_seeds = None
    elif a.push_branch == "kaggle-runs":
        sys.exit("--dry-run must push to a branch other than kaggle-runs")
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
    sd = Path(a.status_dir or f"/kaggle/working/phase_c_{a.stage}_lane{a.lane}")
    sd.mkdir(parents=True, exist_ok=True)
    logf, status = sd / "lane.log", sd / "progress.json"
    log(f"phase C {a.stage} lane {a.lane}/{a.lanes} parallel {a.parallel} branch {a.push_branch}"
        f"{' DRY RUN seeds ' + a.dry_run_seeds if a.dry_run else ''} (elapsed at start "
        f"{(time.time() - t0) / 3600:.2f} h)", logf)
    S = Session(a, logf, t0)
    S.repo.prepare()
    if not S.src.fetch():
        sys.exit(f"branch {MODELS_BRANCH} not found on the remote")
    rc = 0
    try:
        if not S.gate():
            rc = 2
        elif a.stage == "select":
            rc = select_stage(S)
        elif a.stage == "eval":
            rc = eval_stage(S, status)
    finally:
        S.repo.close()
    wk = Path("/kaggle/working")
    nfiles = sum(1 for _ in wk.rglob("*")) if wk.exists() else sum(1 for _ in sd.rglob("*"))
    log(f"exit rc={rc}; {nfiles} file(s) in {wk if wk.exists() else sd}"
        f"{' — WARNING: over 400' if nfiles > 400 else ''}", logf)
    sys.exit(rc)


if __name__ == "__main__":
    main()

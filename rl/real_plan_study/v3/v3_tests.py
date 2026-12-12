"""
v3_tests.py — SUMO-level tests of the v3 exploratory follow-up (PREREGISTRATION Amendment 5.2,
tests (a)-(e)). Validation seeds 101/102 and training seeds only; evaluation seeds (10001-10020 and
20001-20020) are never used. Outputs: rl/results/real_plan_study/v3_exploratory/tests/*.json,
summarised in v3_exploratory/V3_TESTS.md. Scratch training runs are NOT FOR ANALYSIS.

Subcommands (python v3_tests.py <cmd>):
  a_smoke   (a) v2 training smoke with the current code, flag absent AND --forced-green fixed,
            vs the pre-change reference tests/v2_pre_change_smoke_ref.json (policy-parameter
            sha256 of ck_2500/5000/7500/10000 + final, train_log excl. wall_s, action_log).
  a_eval    (a) v2 evaluation path: the 4 Phase C gate episodes (3 v2 models + replica:3:20, main,
            seed 101, 0809) vs phase_b_v2/health/health_episodes.csv @ kaggle-runs 831acc1, every
            field (models and CSV read from git objects of origin/kaggle-runs, sha256 checked).
  bc        (b)+(c) real episodes: a scripted Meltem-preferring policy that would switch away at
            every decision (2x and 3x, seed 101, 0809) in v3 and v2 mode, per-decision checks of
            the extension rule; and a v2 model driven through RPEnv in v3 mode, with a non-hold
            action submitted at every extension step.
  d         (d) baselines: the 112-episode tuning-selection set through rp_batch (design v2) vs the
            stored tuning/selection outputs (every v1 field + green logs byte-equal, 0 enforced
            firings; rp_v2_tests.invariance); plus 3 baseline episodes with forced_green="actuated"
            and max-red not enforced (flag inert) vs the same episodes with the flag off.
  e         (e) v3 training smoke (eps, seed 5101, 10 000 steps, ckpt 2 500, --forced-green
            actuated) twice concurrently: hashes + logs identical; writes the Mac reference
            rl/cloud/reference/v3/mac_smoke_v3.json.
"""
from __future__ import annotations

import csv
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
import v3_episode as V                                  # noqa: E402  (sets sys.path)
import rp_config as C                                   # noqa: E402

STUDY_CODE = HERE.parent
RL = STUDY_CODE.parent
REPO = RL.parent
sys.path.insert(0, str(RL / "cloud"))
OUT = C.RES / "v3_exploratory" / "tests"
REF_V3 = RL / "cloud" / "reference" / "v3"
SCR = Path(os.environ.get("RP_V3_SCRATCH", "/tmp/rp_v3_tests"))
PY = sys.executable
SMOKE_FILES = ["ck_2500_steps.zip", "ck_5000_steps.zip", "ck_7500_steps.zip", "ck_10000_steps.zip",
               "final.zip"]
V2_SMOKE_ARGS = ["--seed", "4101", "--steps", "10000", "--ckpt-interval", "2500", "--design", "v2",
                 "--arm", "eps"]
V3_SMOKE_ARGS = ["--seed", "5101", "--steps", "10000", "--ckpt-interval", "2500", "--design", "v2",
                 "--arm", "eps", "--forced-green", "actuated"]
HEALTH = {"commit": "831acc1", "path": "rl/results/real_plan_study/phase_b_v2/health/health_episodes.csv",
          "sha256": "3ad66c761a9027b71e38c70932efb7df294d8d52b1b05cc93f6f21d050b4475c"}
GATE = [("rl", "eps_4101", "1x"), ("rl", "eps_4102", "3x"), ("rl", "faithful_4101", "3x"),
        ("baseline", "replica:3:20", "1x")]
IDENT = ("tag", "kind", "name", "density", "seed", "window")


def dump(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(obj, open(OUT / name, "w"), indent=1, default=str)


def as_cell(v) -> str:
    v = json.loads(json.dumps(v, default=str))
    return "" if v is None else str(v)


def git_blob(rev_path: str, dest: Path) -> Path:
    r = subprocess.run(["git", "cat-file", "blob", rev_path], cwd=str(REPO), capture_output=True)
    if r.returncode:
        raise RuntimeError(f"git cat-file {rev_path}: {r.stderr.decode()[-200:]}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.stdout)
    return dest


def v2_model(name: str) -> Path:
    """A Phase B v2 final model from origin/kaggle-runs, sha256-checked against phase_c/jobs.json."""
    jobs = json.load(open(C.RES / "phase_c" / "jobs.json"))
    m = next(x for x in jobs["select_stage"]["models"] if x["name"] == name)
    p = git_blob(f"origin/kaggle-runs:{m['model_path']}", SCR / "models" / f"v2_{name}.zip")
    assert V.PE.file_sha256(p) == m["model_sha256"], name
    return p


# ── training-run helpers ───────────────────────────────────────────────────────────────────────
def smoke_result(d: Path) -> dict:
    import make_reference as MR
    rows = [{k: v for k, v in r.items() if k != "wall_s"} for r in csv.DictReader(open(d / "train_log.csv"))]
    acts = list(csv.DictReader(open(d / "action_log.csv")))
    return {"hashes": {f: MR.params_sha256(d / f) for f in SMOKE_FILES}, "train_log_rows": rows,
            "action_log_rows": acts}


def run_trainings(named_args: dict, root: Path) -> dict:
    """Start every rp_train.py run concurrently (own TMPDIR); wait by PID; return results."""
    shutil.rmtree(root, ignore_errors=True)
    procs = {}
    for name, args in named_args.items():
        (root / f"tmp_{name}").mkdir(parents=True)
        lg = open(root / f"{name}.log", "w")
        p = subprocess.Popen([PY, str(STUDY_CODE / "rp_train.py"), *args, "--out-dir", str(root / name)],
                             stdout=lg, stderr=subprocess.STDOUT, cwd=str(STUDY_CODE),
                             env=dict(os.environ, TMPDIR=str(root / f"tmp_{name}")))
        procs[name] = (p, lg)
    t0 = time.time()
    rcs = {}
    for name, (p, lg) in procs.items():
        rcs[name] = p.wait(); lg.close()
    out = {n: smoke_result(root / n) for n in named_args}
    return {"rc": rcs, "seconds": round(time.time() - t0, 1), "runs": out}


def same(a: dict, b: dict) -> dict:
    return {"hashes_equal": a["hashes"] == b["hashes"],
            "train_log_equal": a["train_log_rows"] == b["train_log_rows"] and len(a["train_log_rows"]) > 0,
            "action_log_equal": a["action_log_rows"] == b["action_log_rows"] and len(a["action_log_rows"]) > 0}


# ── (a) ────────────────────────────────────────────────────────────────────────────────────────
def test_a_smoke() -> dict:
    ref = json.load(open(OUT / "v2_pre_change_smoke_ref.json"))
    refr = {"hashes": ref["policy_params_sha256"], "train_log_rows": ref["train_log_rows"],
            "action_log_rows": ref["action_log_rows"]}
    r = run_trainings({"default": V2_SMOKE_ARGS, "explicit_fixed": V2_SMOKE_ARGS + ["--forced-green", "fixed"]},
                      SCR / "a_smoke")
    cmp = {n: same(res, refr) for n, res in r["runs"].items()}
    ok = all(r["rc"][n] == 0 and all(v.values()) for n, v in cmp.items())
    return {"test": "(a) v2 training smoke, flag off, vs pre-change reference", "reference_commit": ref["code_commit"],
            "cmd": ref["cmd"], "rc": r["rc"], "seconds": r["seconds"], "compare_vs_reference": cmp,
            "hashes": r["runs"]["default"]["hashes"], "train_log_rows": len(r["runs"]["default"]["train_log_rows"]),
            "pass": ok}


def _ep_child(spec_json: str):
    """Child process: one episode spec -> JSON on stdout (last line)."""
    spec = json.loads(spec_json)
    V.PE.redirect_demand(spec["work"])
    import torch as th
    th.set_num_threads(1)
    if spec["kind"] == "rl":
        from rp_masked_dqn import RPMaskedDQN
        model = RPMaskedDQN.load(spec["model"], device="cpu")
        row, _, fx = V.rl_episode(model, spec["mode"], spec["scenario"], spec["density"], spec["seed"],
                                  spec["window"])
    else:
        row, _, fx = V.baseline_episode(spec["ctrl"], spec["scenario"], spec["density"], spec["seed"],
                                        spec["window"])
    print(json.dumps({"row": row, "fx": fx}, default=str))


def run_episodes(specs: list[dict], workers=4) -> list[dict]:
    for s in specs:
        V.check_seed(s["seed"], dry_run=True)       # validation seeds only

    def one(s):
        r = subprocess.run([PY, __file__, "_ep", json.dumps(s)], capture_output=True, text=True, cwd=str(HERE))
        if r.returncode:
            raise RuntimeError(f"episode failed {s}: {r.stderr[-500:]}")
        return json.loads(r.stdout.strip().splitlines()[-1])
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, specs))


def test_a_eval() -> dict:
    hp = git_blob(f"{HEALTH['commit']}:{HEALTH['path']}", SCR / "health_episodes_831acc1.csv")
    assert V.PE.file_sha256(hp) == HEALTH["sha256"]
    rows = {r["tag"]: r for r in csv.DictReader(open(hp))}
    specs = []
    for kind, name, dens in GATE:
        base = {"kind": kind, "mode": "v2", "scenario": "main", "density": dens, "seed": 101, "window": "0809",
                "work": str(SCR / "work")}
        if kind == "rl":
            base.update(model=str(v2_model(name)), tag=f"{name}_{dens}_101")
        else:
            base.update(ctrl=name, tag=f"{name.replace(':', '-')}_{dens}_101")
        specs.append(base)
    res = run_episodes(specs)
    eps = []
    for s, r in zip(specs, res):
        ref = rows[s["tag"]]
        diffs = {c: [ref[c], as_cell(r["row"].get(c))] for c in ref if c not in IDENT
                 and ref[c] != as_cell(r["row"].get(c))}
        eps.append({"tag": s["tag"], "fields_compared": sum(1 for c in ref if c not in IDENT),
                    "equal": not diffs, "diffs": diffs})
    return {"test": "(a) v2 evaluation path (flag off) vs Kaggle health_episodes.csv @831acc1",
            "episodes": eps, "pass": all(e["equal"] for e in eps)}


# ── (b) + (c) ──────────────────────────────────────────────────────────────────────────────────
class MeltemFirst:
    """Scripted policy for (b)/(c): PT when valid, else P1/P2 alternating; it wants to switch away
    from P3/P4 at EVERY decision point and never chooses P3/P4 unless it is the only valid action.
    Without the v3 rule a max-red forced green of P3/P4 therefore lasts exactly the 8 s minimum."""

    def decide(self, mask, state):
        """Returns (action, preference); the preference ignores the mask (P1/P2 alternation,
        so in P3/P4 it always wants to switch away)."""
        import numpy as np
        valid = np.flatnonzero(mask > 0.5)
        want = 1 if state["cur"] == 0 else 0
        if len(valid) == 1:
            return int(valid[0]), want
        if mask[C.PT] and state["cur"] != C.PT:
            return C.PT, C.PT
        return (want if mask[want] else int(valid[0])), want


def _bc_child(mode: str, density: str):
    """One scripted episode with per-decision checks. Prints the JSON result."""
    import rp_demand
    from rp_episode import RPEpisode
    V.PE.redirect_demand(str(SCR / "work"))
    dem = rp_demand.demand_file("main", density, 101)
    fg = "actuated" if mode == "v3" else "fixed"
    # same detector set in both modes so the comparison isolates the rule
    ep = RPEpisode("main", [dem, str(C.TRAM_FILES["0809"])], sumo_seed=101, demand_file=dem, design="v2",
                   maxred_enforce=True, forced_green=fg, loop_distances=(20.0,))
    ep.start()
    pol = MeltemFirst()
    s = ep.sched
    checks = {"ext_points": 0, "ext_mask_onehot": 0, "ext_gap_lt_3": 0, "ext_elapsed_lt_max": 0,
              "ext_policy_wanted_other": 0, "ext_executed_hold": 0, "ext_zone_demand_gt0": 0,
              "end_gap_with_gap_ge_3": 0, "end_max_at_max": 0, "violations": []}
    v2_forced_durs = []
    while ep.advance():
        fx_before, cur, el = s.fx, s.cur, s.elapsed
        gap = ep.det.seconds_since_crossing(C.PHASES[cur], 20.0) if cur != C.PT else None
        n_end = len(s.fx_log)
        m = s.mask()
        a, want = pol.decide(m, s.state())
        if mode == "v3" and fx_before is not None and fx_before == cur:
            if s.fx_hold_now:
                checks["ext_points"] += 1
                checks["ext_mask_onehot"] += int(m.tolist() == [float(i == cur) for i in range(5)])
                checks["ext_gap_lt_3"] += int(gap < 3.0)
                checks["ext_elapsed_lt_max"] += int(el < C.MAX_GREEN[C.PHASES[cur]])
                checks["ext_policy_wanted_other"] += int(want is not None and want != cur)
                checks["ext_executed_hold"] += int(a == cur)
                checks["ext_zone_demand_gt0"] += int(ep.det.phase_demand(C.PHASES[cur]) > 0)
            elif len(s.fx_log) > n_end:
                e = s.fx_log[-1]
                if e["end"] == "gap":
                    checks["end_gap_with_gap_ge_3"] += int(gap >= 3.0 and el < C.MAX_GREEN[C.PHASES[cur]])
                elif e["end"] == "max":
                    checks["end_max_at_max"] += int(el == C.MAX_GREEN[C.PHASES[cur]])
                if e["end"] in ("gap", "max") and m.tolist() == [float(i == cur) for i in range(5)] \
                        and m.sum() == 1 and s.maxred_now is None:
                    checks["violations"].append(f"t={ep.t}: mask still hold-only after the end")
            elif not s.forced_now:
                checks["violations"].append(f"t={ep.t}: forced green neither extended nor ended")
        s.apply(int(a), ep.t)
    row = ep.finish()
    if mode == "v2":
        # greens that immediately follow an enforced max-red switch: start = event time + 6 s
        starts = {round(t + C.TRANS_S, 1): p for t, p, _ in s.maxred_events}
        v2_forced_durs = [g["dur"] for g in s.greens if round(g["start"], 1) in starts
                          and g["phase"] == starts[round(g["start"], 1)] and not g.get("truncated")]
    out = {"mode": mode, "density": density, "seed": 101, "window": "0809",
           **{k: row[k] for k in ("car_e3", "tram_delay", "gridlock", "n_arrived_cars", "n_scheduled_cars",
                                  "maxred_firings")}}
    if mode == "v3":
        out.update(fx_summary=s.fx_summary(), checks=checks,
                   fx_durations=[g["actuated_s"] for g in s.fx_log],
                   fx_extended_past_8=sum(1 for g in s.fx_log if g["actuated_s"] > 8))
    else:
        out.update(v2_forced_green_durations=v2_forced_durs)
    print(json.dumps(out, default=str))


def _rl_env_child(model_path: str):
    """(c) through RPEnv (the training env) in v3 mode with a v2 model: at every extension step a
    NON-hold action is submitted; the env must execute hold (and count it invalid)."""
    import numpy as np
    from rp_env import RPEnv
    from rp_masked_dqn import RPMaskedDQN
    V.PE.redirect_demand(str(SCR / "work"))
    import torch as th
    th.set_num_threads(1)
    sigma = json.load(open(C.RES / "sigma_v2.json"))["sigma"]
    model = RPMaskedDQN.load(model_path, device="cpu")
    env = RPEnv(sigma=sigma, train=False, scenario="main", density="2x", demand_seed=101, window="0809",
                design="v2", forced_green="actuated")
    obs, info = env.reset()
    n_ext = n_onehot = n_exec_hold = n_greedy_hold = steps = 0
    done = False
    while not done:
        m = env.action_masks()
        if env.ep.sched.fx_hold_now:
            cur = env.ep.sched.cur
            n_ext += 1
            n_onehot += int(m.tolist() == [float(i == cur) for i in range(5)])
            g, _ = model.predict(obs, deterministic=True, action_mask=m)
            n_greedy_hold += int(int(g) == cur)
            a = (cur + 1) % 4                                   # deliberately a switch
            obs, r, term, trunc, info = env.step(a)
            n_exec_hold += int(info["executed_action"] == cur)
        else:
            a, _ = model.predict(obs, deterministic=True, action_mask=m)
            obs, r, term, trunc, info = env.step(int(a))
        steps += 1
        done = term or trunc
    le = env.last_episode
    env.close()
    print(json.dumps({"steps": steps, "extension_steps": n_ext, "mask_onehot_hold": n_onehot,
                      "greedy_masked_choice_hold": n_greedy_hold, "executed_hold_after_switch_request": n_exec_hold,
                      "invalid_actions_counted": le["invalid_actions"], "fx_starts": le["fx_starts"],
                      "fx_ext_points": le["fx_ext_points"], "gridlock": le["gridlock"]}, default=str))


def test_bc() -> dict:
    jobs = [("v3", "2x"), ("v3", "3x"), ("v2", "2x"), ("v2", "3x")]

    def one(j):
        r = subprocess.run([PY, __file__, "_bc", *j], capture_output=True, text=True, cwd=str(HERE))
        if r.returncode:
            raise RuntimeError(r.stderr[-800:])
        return json.loads(r.stdout.strip().splitlines()[-1])
    model = v2_model("eps_4102")
    with ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(one, jobs))
    r = subprocess.run([PY, __file__, "_rlenv", str(model)], capture_output=True, text=True, cwd=str(HERE))
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    rlenv = json.loads(r.stdout.strip().splitlines()[-1])
    v3 = [x for x in rows if x["mode"] == "v3"]
    b_ok = all(x["fx_summary"]["fx_starts"] > 0 and x["fx_extended_past_8"] > 0
               and x["checks"]["ext_points"] == x["checks"]["ext_gap_lt_3"] == x["checks"]["ext_elapsed_lt_max"]
               and x["fx_summary"]["fx_end_gap"] == x["checks"]["end_gap_with_gap_ge_3"]
               and x["fx_summary"]["fx_end_max"] == x["checks"]["end_max_at_max"]
               and not x["checks"]["violations"] for x in v3)
    b_ok = b_ok and sum(x["fx_summary"]["fx_end_gap"] for x in v3) > 0
    c_ok = all(x["checks"]["ext_points"] == x["checks"]["ext_mask_onehot"] == x["checks"]["ext_executed_hold"]
               and x["checks"]["ext_policy_wanted_other"] > 0 for x in v3)
    c_ok = c_ok and rlenv["extension_steps"] > 0 and rlenv["extension_steps"] == rlenv["mask_onehot_hold"] \
        == rlenv["executed_hold_after_switch_request"] == rlenv["greedy_masked_choice_hold"] \
        and rlenv["invalid_actions_counted"] >= rlenv["extension_steps"]
    v2_8 = all(all(d == C.MIN_GREEN["P1"] for d in x["v2_forced_green_durations"]) and x["v2_forced_green_durations"]
               for x in rows if x["mode"] == "v2")
    return {"test": "(b) forced green extends past 8 s while the 20 m detector reports demand, ends by gap-out "
                    "or at max; (c) actions masked during the extension",
            "scripted_episodes": rows, "rl_env_v3_with_v2_model_eps_4102": rlenv,
            "b_pass": b_ok, "c_pass": c_ok, "contrast_v2_forced_greens_all_8s": v2_8,
            "max_out_observed": sum(x["fx_summary"]["fx_end_max"] for x in v3),
            "note": "max-out at exactly max green is also covered by test_v3.py "
                    "(test_extension_stops_exactly_at_max_green)",
            "pass": bool(b_ok and c_ok)}


# ── (d) ────────────────────────────────────────────────────────────────────────────────────────
def _inert_child(ctrl: str, density: str):
    """A baseline episode with forced_green='actuated' and max-red NOT enforced (flag inert)."""
    import rp_demand
    from rp_controllers import build
    from rp_episode import RPEpisode
    dem = rp_demand.demand_file("main", density, 101)
    c = build(ctrl)
    c.reset()
    ep = RPEpisode("main", [dem, str(C.TRAM_FILES["0809"])], sumo_seed=101, loop_distances=c.loop_distances,
                   demand_file=dem, design="v2", maxred_enforce=False, forced_green="actuated")
    ep.start()
    while ep.advance():
        ep.sched.apply(int(c.decide(ep.sched.mask(), ep.sched.state(), ep.det)), ep.t)
    row = ep.finish()
    print(json.dumps({"row": row, "greens": ep.sched.greens}, default=str))


def test_d() -> dict:
    import rp_v2_tests as T2
    jobs = json.load(open(C.RES / "tuning" / "jobs_selection.json"))
    jf = SCR / "d_jobs_v2.json"
    jf.parent.mkdir(parents=True, exist_ok=True)
    json.dump([{**j, "design": "v2"} for j in jobs], open(jf, "w"))
    out = SCR / "d_selection_v2"
    shutil.rmtree(out, ignore_errors=True)
    t0 = time.time()
    r = subprocess.run([PY, str(STUDY_CODE / "rp_batch.py"), "--jobs", str(jf), "--out-dir", str(out)],
                       capture_output=True, text=True, cwd=str(STUDY_CODE), env=dict(os.environ, MAX_WORKERS="4"))
    inv = T2.invariance(C.RES / "tuning" / "selection", out)
    inv_ok = inv["pass"] and inv["episodes"] == len(jobs)
    from rp_run import run_one
    inert = []
    for ctrl, dens in (("replica:3:20", "2x"), ("mp:headlink", "3x"), ("fixed", "3x")):
        p = subprocess.run([PY, __file__, "_inert", ctrl, dens], capture_output=True, text=True, cwd=str(HERE))
        if p.returncode:
            raise RuntimeError(p.stderr[-800:])
        on = json.loads(p.stdout.strip().splitlines()[-1])
        row, greens, _, _ = run_one(ctrl, "main", dens, 101, "0809", design="v2")
        off = json.loads(json.dumps({"row": row, "greens": greens}, default=str))
        common = [k for k in off["row"] if k in on["row"] and k not in ("controller", "scenario", "density", "seed", "window")]
        diffs = {k: [off["row"][k], on["row"][k]] for k in common if off["row"][k] != on["row"][k]}
        inert.append({"ctrl": ctrl, "density": dens, "fields_compared": len(common), "diffs": diffs,
                      "greens_equal": on["greens"] == off["greens"],
                      "fx_starts_with_flag": on["row"].get("fx_starts")})
    inert_ok = all(not x["diffs"] and x["greens_equal"] and x["fx_starts_with_flag"] == 0 for x in inert)
    return {"test": "(d) baselines byte-identical", "batch_rc": r.returncode, "batch_seconds": round(time.time() - t0, 1),
            "selection112_vs_stored": {k: v for k, v in inv.items() if k != "mismatches"},
            "selection112_mismatches_first5": inv.get("mismatches", [])[:5],
            "inert_flag_baselines": inert, "pass": bool(inv_ok and inert_ok)}


# ── (e) ────────────────────────────────────────────────────────────────────────────────────────
def test_e() -> dict:
    r = run_trainings({"g1": V3_SMOKE_ARGS, "g2": V3_SMOKE_ARGS}, SCR / "e_smoke")
    g1, g2 = r["runs"]["g1"], r["runs"]["g2"]
    cmp = same(g1, g2)
    ok = r["rc"] == {"g1": 0, "g2": 0} and all(cmp.values())
    fx = [{k: x[k] for k in ("episode", "num_timesteps", "fx_starts", "fx_ext_points", "fx_end_gap", "fx_end_max",
                             "gridlock")} for x in g1["train_log_rows"]]
    if ok:
        REF_V3.mkdir(parents=True, exist_ok=True)
        import platform_check as PC
        json.dump({"what": "v3 training smoke on the reference Mac (NOT the Kaggle reference: Kaggle training "
                           "is not bit-identical to the Mac, KAGGLE_DETERMINISM.md). The Kaggle gate compares "
                           "only its warm-up rows (episodes ending at num_timesteps <= learning_starts = 1000, "
                           "no gradient update yet) with this file; the full Kaggle reference "
                           "kaggle_smoke_reference_v3.json is created by the first passing Intel gate.",
                   "smoke_args": V3_SMOKE_ARGS, "cpu": PC.cpu_name(), "learning_starts": 1000,
                   "policy_params_sha256": g1["hashes"], "train_log_rows": g1["train_log_rows"],
                   "action_log_rows": g1["action_log_rows"]},
                  open(REF_V3 / "mac_smoke_v3.json", "w", newline="\n"), indent=1)
    return {"test": "(e) v3 training smoke deterministic across two concurrent runs (Mac)", "args": V3_SMOKE_ARGS,
            "rc": r["rc"], "seconds": r["seconds"], "g1_vs_g2": cmp, "hashes": g1["hashes"],
            "episodes": len(g1["train_log_rows"]), "fx_per_episode": fx,
            "mac_reference_written": str((REF_V3 / "mac_smoke_v3.json").relative_to(REPO)) if ok else None,
            "pass": bool(ok)}


def main():
    cmd = sys.argv[1]
    if cmd == "_ep":
        return _ep_child(sys.argv[2])
    if cmd == "_bc":
        return _bc_child(sys.argv[2], sys.argv[3])
    if cmd == "_rlenv":
        return _rl_env_child(sys.argv[2])
    if cmd == "_inert":
        return _inert_child(sys.argv[2], sys.argv[3])
    SCR.mkdir(parents=True, exist_ok=True)
    fn = {"a_smoke": test_a_smoke, "a_eval": test_a_eval, "bc": test_bc, "d": test_d, "e": test_e}[cmd]
    t0 = time.time()
    res = fn()
    res["wall_s"] = round(time.time() - t0, 1)
    res["date"] = time.strftime("%Y-%m-%d %H:%M")
    dump(f"{cmd}.json", res)
    print(json.dumps({k: v for k, v in res.items() if k in ("test", "pass", "b_pass", "c_pass", "wall_s")}, indent=1))
    sys.exit(0 if res["pass"] else 1)


if __name__ == "__main__":
    main()

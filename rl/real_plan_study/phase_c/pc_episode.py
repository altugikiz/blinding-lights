"""
pc_episode.py — one Phase C episode (PHASE_C_PLAN.md §3, §5) and the seed guards.

Used by rl/cloud/phase_c_kaggle.py for the gate, the select stage and the eval stage, so the gate
checks exactly the code that runs the evaluation.

* RL: the loop of rp_health.rl_episode (greedy, scheduler's exact mask; design "v2" -> max-red
  enforced, "v1" -> unchanged v1 path) with the full RPEpisode.finish row, the green log, and the
  first-decision bookkeeping used by the alternation-like flag (PHASE_C_PLAN §1.1).
  rp_health.rl_episode itself refuses evaluation seeds, so the loop is reproduced here; equality
  with rp_health on validation seeds is checked by the gate and by test_phase_c.py.
* Baselines: rp_run.run_one (unchanged study code) with design "v2" (shadow max-red).
* Demand files are written under a work directory (rp_demand.DEMAND_DIR / LEDGER redirected in this
  process), never into the repository checkout.

Seed guards (PHASE_C_PLAN §5, STEP 4 hard assertion):
  * dry_run=True  -> any seed >= 10000 raises SeedError;
  * dry_run=False -> a seed >= 10000 is allowed only if the FROZEN jobs.json (sha256 ==
    FROZEN_JOBS_SHA256) lists it: an evaluation seed (eval_seeds) or the pre-registered D10
    collapse-probe seed (select_stage.collapse_probe.seed = 1 100 005, PREREGISTRATION §4a D10);
    every other seed >= 10000 raises. (The dry run therefore cannot re-run the probe; see the
    select stage.)
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
for p in (str(STUDY), str(STUDY.parent)):
    if p not in sys.path:
        sys.path.insert(0, p)

REPO = STUDY.parents[1]
JOBS_JSON = REPO / "rl" / "results" / "real_plan_study" / "phase_c" / "jobs.json"
FROZEN_JOBS_SHA256 = "d162eb679ec8f4826476e5982d60c20f2b82afea89dae80735d0b3cd7bd63c56"
EVAL_SEED_FLOOR = 10000
PREREG_EVAL_SEEDS = list(range(10001, 10021))


class SeedError(RuntimeError):
    pass


def file_sha256(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def frozen_eval_seeds(jobs_path=JOBS_JSON) -> list[int]:
    """The evaluation seeds, read ONLY from the frozen jobs.json (hash-checked)."""
    h = file_sha256(jobs_path)
    if h != FROZEN_JOBS_SHA256:
        raise SeedError(f"jobs.json sha256 {h} != frozen {FROZEN_JOBS_SHA256}")
    seeds = json.load(open(jobs_path, encoding="utf-8"))["eval_seeds"]
    if seeds != PREREG_EVAL_SEEDS:
        raise SeedError("jobs.json eval_seeds differ from PREREGISTRATION §7")
    return seeds


def frozen_probe_seed(jobs_path=JOBS_JSON) -> int:
    frozen_eval_seeds(jobs_path)                       # hash check
    return int(json.load(open(jobs_path, encoding="utf-8"))["select_stage"]["collapse_probe"]["seed"])


def check_seed(seed: int, dry_run: bool, jobs_path=JOBS_JSON) -> None:
    seed = int(seed)
    if dry_run:
        if seed >= EVAL_SEED_FLOOR:
            raise SeedError(f"dry run: seed {seed} >= {EVAL_SEED_FLOOR} refused")
        return
    if seed >= EVAL_SEED_FLOOR and seed not in frozen_eval_seeds(jobs_path) \
            and seed != frozen_probe_seed(jobs_path):
        raise SeedError(f"seed {seed} >= {EVAL_SEED_FLOOR} is not listed in the frozen jobs.json")


def redirect_demand(work_dir) -> None:
    """Write demand files and the U-turn removal ledger under work_dir (this process only)."""
    import rp_demand
    d = Path(work_dir) / "demand"
    d.mkdir(parents=True, exist_ok=True)
    rp_demand.DEMAND_DIR = d
    rp_demand.LEDGER = d / "uturn_removed.csv"


def demand_path(scenario: str, density: str, seed: int) -> str:
    import rp_demand
    return rp_demand.demand_file(scenario, density, seed)


def episode_tag(label: str, scenario: str, density: str, seed: int, window: str) -> str:
    return f"{label}__{scenario}_{density}_{seed}_{window}"


def rl_episode(model, design: str, scenario: str, density: str, seed: int, window: str):
    """Greedy RL episode (rp_health.rl_episode semantics). Returns (row, greens)."""
    import numpy as np
    import torch as th
    import rp_config as C
    from rp_episode import RPEpisode
    dem = demand_path(scenario, density, seed)
    ep = RPEpisode(scenario, [dem, str(C.TRAM_FILES[window])], sumo_seed=seed, demand_file=dem,
                   design=design, maxred_enforce=(design == "v2"))
    ep.start()
    raw, ex = np.zeros(5, int), np.zeros(5, int)
    pt_valid = pt_chosen = 0
    first_dec = first_switch = 0
    last_green_idx = -1
    while ep.advance():
        m = ep.sched.mask()
        st = ep.sched.state()
        obs = ep.det.rl_observation(st["cur"], st["elapsed"])
        with th.no_grad():
            q = model.q_net(th.tensor(obs[None], dtype=th.float32))[0].numpy()
        raw[int(q.argmax())] += 1
        act, _ = model.predict(obs, deterministic=True, action_mask=m)
        act = int(act)
        ex[act] += 1
        unforced = m[C.PT] > 0.5 and ep.det.tram_max_wait() < C.TRAM_FORCE_S
        pt_valid += int(unforced)
        pt_chosen += int(unforced and act == C.PT)
        gi = len(ep.sched.greens)                      # index of the current green
        if gi != last_green_idx:                       # first decision point of this green
            last_green_idx = gi
            if m[st["cur"]] > 0.5:                     # holding was valid
                first_dec += 1
                first_switch += int(act != st["cur"])
        ep.sched.apply(act, ep.t)
    row = ep.finish()
    row.update({f"raw_a{i}": int(raw[i]) for i in range(5)})
    row.update({f"exec_a{i}": int(ex[i]) for i in range(5)})
    row.update(pt_valid_unforced=pt_valid, pt_chosen_unforced=pt_chosen,
               first_decisions_hold_valid=first_dec, first_decision_switches=first_switch)
    return row, ep.sched.greens


def baseline_episode(ctrl: str, design: str, scenario: str, density: str, seed: int, window: str,
                     allow_eval: bool):
    from rp_run import run_one
    row, greens, _, _ = run_one(ctrl, scenario, density, seed, window, allow_eval_seeds=allow_eval,
                                design=design)
    for k in ("controller", "scenario", "density", "seed", "window"):
        row.pop(k, None)
    return row, greens


def run_spec(spec: dict, model_file: str | None, dry_run: bool, jobs_path=JOBS_JSON):
    """Run one episode spec {kind, label, design, scenario, density, seed, window, [ctrl]}.
    The seed is checked here, in the process that runs SUMO."""
    check_seed(spec["seed"], dry_run, jobs_path)
    allow_eval = (not dry_run) and int(spec["seed"]) in PREREG_EVAL_SEEDS
    if spec["kind"] == "rl":
        import torch as th
        th.set_num_threads(1)
        from rp_masked_dqn import RPMaskedDQN
        model = RPMaskedDQN.load(model_file, device="cpu")
        row, greens = rl_episode(model, spec["design"], spec["scenario"], spec["density"],
                                 int(spec["seed"]), spec["window"])
    else:
        row, greens = baseline_episode(spec["ctrl"], spec["design"], spec["scenario"],
                                       spec["density"], int(spec["seed"]), spec["window"], allow_eval)
    ident = {k: spec.get(k) for k in ("unit", "label", "kind", "design", "arm", "train_seed",
                                      "scenario", "density", "seed", "window")}
    return {**ident, **row}, greens

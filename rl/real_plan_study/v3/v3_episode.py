"""
v3_episode.py — episodes of the v3 exploratory follow-up (PREREGISTRATION Amendment 5,
rl/results/real_plan_study/v3_exploratory/V3_PLAN.md). EXPLORATORY, not confirmatory.

Used by the tests (test_v3.py), the Mac reference generator (make_v3_reference.py) and the Kaggle
runner (rl/cloud/v3_kaggle.py), so the gates check exactly the code that runs on Kaggle.

* mode "v3": greedy RL episode with design v2, max-red enforced and forced_green="actuated"
  (the loop of phase_c/pc_episode.rl_episode, plus the forced-green log and the number of
  decisions whose mask was a forced extension).
* mode "v2": phase_c/pc_episode.rl_episode itself (the Phase C v2 code path, unchanged).
* baselines: rp_run.run_one with design "v2" (shadow max-red; unchanged study code path).
* collapse_probe: the D10 probe (2x main, demand/SUMO seed 1 100 005, window 0809) under the v3
  mask; collapse on EXECUTED actions (Amendment 4 corrigendum 2), raw share reported, plus the
  first-decision bookkeeping of the alternation-like flag (PHASE_C_PLAN §1.1).

Seed guard (check_seed), in every process that runs SUMO for an evaluation spec:
  * the Phase C evaluation seeds 10001-10020 are ALWAYS refused (Amendment 5.4);
  * dry_run=True  -> any seed >= 10000 is refused;
  * dry_run=False -> a seed >= 10000 must be listed in the frozen jobs_v3.json (sha256 ==
    FROZEN_JOBS_V3_SHA256) as an evaluation seed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
for p in (str(STUDY), str(STUDY / "phase_c"), str(STUDY.parent)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pc_episode as PE                     # noqa: E402  (redirect_demand, demand_path, sha256, v2 loop)

REPO = STUDY.parents[1]
V3_REL = "rl/results/real_plan_study/v3_exploratory"
JOBS_V3 = REPO / V3_REL / "jobs_v3.json"
# sha256 of the frozen jobs_v3.json; written by make_jobs_v3.py's freeze step (see V3_PLAN.md)
FROZEN_JOBS_V3_SHA256 = "33fd7c03b119998abd6e21e0303b9f5766eed276694f6a10e2b54265bf5baee7"
PHASE_C_EVAL_SEEDS = set(range(10001, 10021))
EVAL_SEED_FLOOR = 10000
V3_EVAL_SEEDS = list(range(20001, 20021))      # Amendment 5.4
MODES = ("v3", "v2")


class SeedError(RuntimeError):
    pass


def frozen_jobs(jobs_path=JOBS_V3) -> dict:
    """The frozen v3 job list (hash-checked)."""
    h = PE.file_sha256(jobs_path)
    if FROZEN_JOBS_V3_SHA256 is None or h != FROZEN_JOBS_V3_SHA256:
        raise SeedError(f"jobs_v3.json sha256 {h} != frozen {FROZEN_JOBS_V3_SHA256}")
    j = json.load(open(jobs_path, encoding="utf-8"))
    if j["eval"]["eval_seeds"] != V3_EVAL_SEEDS:
        raise SeedError("jobs_v3.json eval_seeds differ from Amendment 5.4")
    return j


def check_seed(seed: int, dry_run: bool, jobs_path=JOBS_V3) -> None:
    seed = int(seed)
    if seed in PHASE_C_EVAL_SEEDS:
        raise SeedError(f"seed {seed} is a Phase C evaluation seed; v3 never uses 10001-10020")
    if dry_run:
        if seed >= EVAL_SEED_FLOOR:
            raise SeedError(f"dry run: seed {seed} >= {EVAL_SEED_FLOOR} refused")
        return
    if seed >= EVAL_SEED_FLOOR and seed not in frozen_jobs(jobs_path)["eval"]["eval_seeds"]:
        raise SeedError(f"seed {seed} >= {EVAL_SEED_FLOOR} is not listed in the frozen jobs_v3.json")


def _greedy_loop(ep, model):
    """Greedy decisions with the scheduler's exact mask (pc_episode.rl_episode semantics) plus
    the v3 extension-forced decision count. Returns the bookkeeping dict."""
    import numpy as np
    import torch as th
    import rp_config as C
    raw, ex = np.zeros(5, int), np.zeros(5, int)
    pt_valid = pt_chosen = first_dec = first_switch = n_fx = 0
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
        n_fx += int(ep.sched.fx_hold_now)
        unforced = m[C.PT] > 0.5 and ep.det.tram_max_wait() < C.TRAM_FORCE_S
        pt_valid += int(unforced)
        pt_chosen += int(unforced and act == C.PT)
        gi = len(ep.sched.greens)
        if gi != last_green_idx:                       # first decision point of this green
            last_green_idx = gi
            if m[st["cur"]] > 0.5:                     # holding was valid
                first_dec += 1
                first_switch += int(act != st["cur"])
        ep.sched.apply(act, ep.t)
    return {"raw": raw, "ex": ex, "pt_valid_unforced": pt_valid, "pt_chosen_unforced": pt_chosen,
            "first_decisions_hold_valid": first_dec, "first_decision_switches": first_switch,
            "n_fx_forced_decisions": n_fx}


def _v3_episode(model, scenario: str, route_files: list, sumo_seed: int, demand_file: str):
    import rp_config as C  # noqa: F401
    from rp_episode import RPEpisode
    ep = RPEpisode(scenario, route_files, sumo_seed=sumo_seed, demand_file=demand_file,
                   design="v2", maxred_enforce=True, forced_green="actuated")
    ep.start()
    b = _greedy_loop(ep, model)
    row = ep.finish()
    row.update({f"raw_a{i}": int(b["raw"][i]) for i in range(5)})
    row.update({f"exec_a{i}": int(b["ex"][i]) for i in range(5)})
    row.update({k: b[k] for k in ("pt_valid_unforced", "pt_chosen_unforced", "first_decisions_hold_valid",
                                  "first_decision_switches", "n_fx_forced_decisions")})
    return row, ep.sched.greens, ep.sched.fx_log


def rl_episode(model, mode: str, scenario: str, density: str, seed: int, window: str):
    """Returns (row, greens, fx_log). mode "v2" runs the Phase C function unchanged."""
    import rp_config as C
    assert mode in MODES, mode
    if mode == "v2":
        row, greens = PE.rl_episode(model, "v2", scenario, density, seed, window)
        return row, greens, []
    dem = PE.demand_path(scenario, density, seed)
    return _v3_episode(model, scenario, [dem, str(C.TRAM_FILES[window])], seed, dem)


def baseline_episode(ctrl: str, scenario: str, density: str, seed: int, window: str):
    """Unchanged study code path (rp_run.run_one, design v2 = shadow max-red)."""
    from rp_run import run_one
    row, greens, _, _ = run_one(ctrl, scenario, density, seed, window, design="v2")
    for k in ("controller", "scenario", "density", "seed", "window"):
        row.pop(k, None)
    return row, greens, []


def run_spec(spec: dict, model_file: str | None, dry_run: bool, jobs_path=JOBS_V3):
    """One episode spec {kind, label, mode, scenario, density, seed, window, [ctrl]}; the seed is
    checked here, in the process that runs SUMO. Returns (row, greens, fx_log)."""
    check_seed(spec["seed"], dry_run, jobs_path)
    if spec["kind"] == "rl":
        import torch as th
        th.set_num_threads(1)
        from rp_masked_dqn import RPMaskedDQN
        model = RPMaskedDQN.load(model_file, device="cpu")
        row, greens, fx = rl_episode(model, spec["mode"], spec["scenario"], spec["density"],
                                     int(spec["seed"]), spec["window"])
    else:
        row, greens, fx = baseline_episode(spec["ctrl"], spec["scenario"], spec["density"],
                                           int(spec["seed"]), spec["window"])
    ident = {k: spec.get(k) for k in ("unit", "label", "kind", "mode", "train_seed", "scenario",
                                      "density", "seed", "window", "block")}
    return {**ident, **row}, greens, fx


PROBE = {"seed": 1_100_005, "density": "2x", "window": "0809", "scenario": "main"}   # §4a D10


def collapse_probe(model_path, work) -> dict:
    """D10 probe under the v3 mask (as phase_b_kaggle.collapse_probe, design v2, plus the
    forced-green counts and the alternation bookkeeping)."""
    import torch as th
    import rp_config as C
    import rp_demand
    from rp_masked_dqn import RPMaskedDQN
    th.set_num_threads(1)
    dem = rp_demand.main_file(C.LEVELNUM[PROBE["density"]], PROBE["seed"], out_dir=Path(work))
    model = RPMaskedDQN.load(str(model_path), device="cpu")
    row, _, _ = _v3_episode(model, PROBE["scenario"], [dem, str(C.TRAM_FILES[PROBE["window"]])],
                            PROBE["seed"], dem)
    raw = [row[f"raw_a{i}"] for i in range(5)]
    ex = [row[f"exec_a{i}"] for i in range(5)]
    n = sum(raw)
    top, etop = (max(raw) / n, max(ex) / n) if n else (0.0, 0.0)
    fd = row["first_decisions_hold_valid"]
    alt = row["first_decision_switches"] / fd if fd else None
    return {"decisions": n, **{f"raw_a{i}": raw[i] for i in range(5)},
            **{f"applied_a{i}": ex[i] for i in range(5)},
            "raw_top_share": round(top, 4), "exec_top_share": round(etop, 4),
            "collapsed": int(etop >= 0.95), "collapsed_raw": int(top >= 0.95),
            "car_e3": row["car_e3"], "tram_delay": row["tram_delay"], "gridlock": row["gridlock"],
            "maxred_firings": row["maxred_firings"],
            "first_decisions_hold_valid": fd, "first_decision_switches": row["first_decision_switches"],
            "alternation_share": round(alt, 4) if alt is not None else "",
            "alternation_like": int(alt is not None and alt >= 0.95),
            **{k: row[k] for k in row if k.startswith("fx_")},
            "n_fx_forced_decisions": row["n_fx_forced_decisions"]}

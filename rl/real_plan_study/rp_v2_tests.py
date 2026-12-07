"""
rp_v2_tests.py — pre-training tests of design v2 (PREREGISTRATION Amendment 4 J). Validation seeds
101/102 and training seeds only; evaluation seeds 10001-10020 are refused everywhere. Outputs are
written to rl/results/real_plan_study/phase_b_v2_tests/ (JSON/CSV) and summarised in
PHASE_B_V2_TESTS.md. Nothing here trains a study model (the training runs are 10 000-step scratch
runs for determinism/resume only).

Subcommands (python rp_v2_tests.py <cmd> [...]):
  unit         max-red unit tests (fake detector): thresholds, r_p, demand, precedence with the 60 s
               force, ordering, shadow mode; reward unit tests (exit term gone, backlog lowers);
               deadlock-termination unit tests.
  scripted     D6 "skip P3+P4" and "skip P3" scripted policies under v2 (max-red enforced) on
               validation seed 101, 1x, window 0809.
  invariance   compare a v2 baseline batch with v1 outputs (every v1 field + green log byte-equal,
               0 enforced firings); args: <v1_dir> <v2_dir> <out_name>.
  obs          clip fractions v1 vs v2 per feature group on the health episodes of 2 v1 models.
  reward       D4 branching states: discounted reward return vs true waiting, Spearman v1 vs v2.
  deadlock     scripted deadlocking TRAINING episode (max-red disabled for the test only) through
               SB3's DummyVecEnv and the v2 replay buffer: terminal, penalty, no bootstrap.
  train        determinism (same seed twice; 1 vs 4 workers) and kill-and-resume for both arms
               under v2, plus the v1 faithful smoke reproduction (v1 path untouched).
"""
from __future__ import annotations

import csv
import json
import math
import os
import signal
import subprocess
import sys
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
RL = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "diag"))
sys.path.insert(0, str(RL / "cloud"))
import numpy as np                                   # noqa: E402

import rp_config as C                                # noqa: E402

OUT = C.RES / "phase_b_v2_tests"
EVAL_SEEDS = set(range(10001, 10021))
SCR = Path(os.environ.get("RP_V2_SCRATCH", "/tmp/rp_v2_tests"))


def dump(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(obj, open(OUT / name, "w"), indent=1, default=str)


def wcsv(path: Path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader(); w.writerows(rows)


# ═════════════════════════════════════════════════════════════════════════════ unit
class FakeDet:
    """Detector stub: demand per phase, tram wait, tram detection."""

    def __init__(self):
        self.demand = {p: 0 for p in C.PHASES}
        self.wait = 0.0
        self.detected = False
        self.demand_reads = 0

    def tram_detected(self):
        return self.detected

    def tram_max_wait(self):
        return self.wait

    def phase_demand(self, p):
        self.demand_reads += 1
        return self.demand[p]


def _fake_sched(design="v2", enforce=True):
    import rp_scheduler
    rp_scheduler.traci = types.SimpleNamespace(trafficlight=types.SimpleNamespace(
        setPhase=lambda *a: None, setPhaseDuration=lambda *a: None,
        setProgram=lambda *a: None, getProgram=lambda *a: None))
    plan = {"index": {n: (0, "") for n in
                      C.PHASES + [f"{x}:{a}->{b}" for x in ("Y", "AR") for a in C.PHASES for b in C.PHASES]},
            "program": "x"}
    det = FakeDet()
    return rp_scheduler.Scheduler(plan, det, design=design, maxred_enforce=enforce), det


def _run_to_decision(s, t0):
    t = t0
    while True:
        t += 1
        if s.tick(t):
            return t


def unit_tests() -> dict:
    res = {}
    ok = lambda k, c, info=None: res.__setitem__(k, {"pass": bool(c), **({"info": info} if info is not None else {})})
    ok("R_values", C.MAXRED_R == {"P1": 159, "P2": 169, "P3": 184, "P4": 184}, C.MAXRED_R)

    # r_p from t=0 for P2-P4; P1 green -> no forcing before R; demand needed
    s, det = _fake_sched()
    det.demand.update(P1=5, P2=5, P3=5, P4=5)
    t = _run_to_decision(s, 0)                 # t = 8, P1 green
    m = s.mask()
    ok("no_force_before_R", m.tolist() == [1, 1, 1, 1, 0] and s.maxred_now is None, m.tolist())
    # hold P1 (fake: allow holds beyond max by manipulating elapsed) and jump time to t = 184
    s.now = 184.0
    m = s.mask()
    # P3, P4 overdue by 0 (184-184), P2 by 15: largest excess first -> P2
    ok("largest_excess_first", m.tolist() == [0, 1, 0, 0, 0] and s.maxred_now == 1, m.tolist())
    det.demand["P2"] = 0
    m = s.mask()
    ok("no_force_without_demand_and_tie_lower_index", m.tolist() == [0, 0, 1, 0, 0], m.tolist())
    det.demand.update(P3=0, P4=0)
    m = s.mask()
    ok("no_demand_no_force", m.tolist() == [1, 1, 1, 1, 0] and s.maxred_now is None, m.tolist())
    # threshold boundary: r = R - 1 does not fire, r = R fires
    det.demand.update(P2=3, P3=0, P4=0)
    s.now = 168.0
    m1 = s.mask().tolist()
    s.now = 169.0
    m2 = s.mask().tolist()
    ok("threshold_boundary_P2", m1 == [1, 1, 1, 1, 0] and m2 == [0, 1, 0, 0, 0], [m1, m2])
    # demand is read only for phases past R
    det.demand_reads = 0
    s.now = 100.0
    s.mask()
    ok("demand_read_only_when_past_R", det.demand_reads == 0, det.demand_reads)

    # precedence: the 60 s tram force first
    s.now = 300.0
    det.demand.update(P2=3, P3=3, P4=3)
    det.wait = 60.0
    det.detected = True
    m = s.mask()
    ok("tram_force_precedence", m.tolist() == [0, 0, 0, 0, 1] and s.maxred_now is None, m.tolist())
    det.wait = 0.0
    m = s.mask()
    ok("maxred_after_force_clears", m.sum() == 1 and m[4] == 0, m.tolist())

    # firing counted on apply; r_p resets when the phase is served
    s2, det2 = _fake_sched()
    det2.demand.update(P1=1, P2=1, P3=1, P4=1)
    t = _run_to_decision(s2, 0)
    s2.now = 200.0
    m = s2.mask()
    p = int(np.flatnonzero(m)[0])
    s2.apply(p, 200.0)
    ok("firing_counted", s2.maxred_firings == 1 and s2.maxred_by_phase[p] == 1
       and s2.last_end[0] == 200.0, {"p": p, "firings": s2.maxred_firings})
    # after the switch to p, p's red time is 0 once green
    tt = 200.0
    while s2.mode != "green":
        tt += 1; s2.tick(tt)
    ok("served_phase_red_time_zero", s2.red_time(p) == 0.0 and s2.cur == p)

    # shadow mode: mask unchanged, counts only
    s3, det3 = _fake_sched(enforce=False)
    det3.demand.update(P1=1, P2=1, P3=1, P4=1)
    _run_to_decision(s3, 0)
    s3.now = 200.0
    m = s3.mask()
    ok("shadow_mask_unchanged", m.tolist() == [1, 1, 1, 1, 0] and s3.maxred_now is not None, m.tolist())
    s3.apply(0, 200.0)                        # hold P1, differs from the would-be phase
    ok("shadow_counted", s3.shadow_points == 1 and s3.shadow_differs == 1 and s3.maxred_firings == 0)

    # v1: no max-red state ever
    s4, det4 = _fake_sched(design="v1", enforce=True)
    det4.demand.update(P1=1, P2=1, P3=1, P4=1)
    _run_to_decision(s4, 0)
    s4.now = 500.0
    m = s4.mask()
    ok("v1_untouched", m.tolist() == [1, 1, 1, 1, 0] and s4.maxred_now is None
       and s4.maxred_enforce is False and det4.demand_reads == 0)

    # PT current + overdue phase -> switch away from PT allowed (PT min green respected by
    # the decision schedule)
    s5, det5 = _fake_sched()
    det5.demand.update(P1=1, P2=1, P3=1, P4=1)
    det5.detected = True
    _run_to_decision(s5, 0)
    s5.mask(); s5.apply(4, 8.0)
    tt = 8.0
    while not s5.tick(tt + 1):
        tt += 1
    tt += 1
    s5.now = 250.0
    m = s5.mask()
    ok("overdue_from_PT", s5.cur == 4 and m.sum() == 1 and m[4] == 0, m.tolist())

    # reward unit tests (v1 vs v2) on a stub zone-feature computer
    import rp_detectors
    D = rp_detectors.DetectorInterface.__new__(rp_detectors.DetectorInterface)
    zf = types.SimpleNamespace(n_in=10, n_out=0, n_tram=0)
    zf.zone_pressure = lambda z: float(zf.n_out - zf.n_in)
    zf._incoming_zone_count = lambda z: zf.n_in
    zf.tram_zone_count = lambda z: zf.n_tram
    D.zf = zf
    pend = []
    D.backlog = lambda: len([v for v in pend if not v.startswith("tram")])
    D.design = "v1"
    r1a = D.rl_reward_raw(); zf.n_out = 20; r1b = D.rl_reward_raw(); zf.n_out = 0
    D.design = "v2"
    r2a = D.rl_reward_raw(); zf.n_out = 20; r2b = D.rl_reward_raw()
    ok("exit_term_v1_raises_reward", r1b - r1a == 20.0, [r1a, r1b])
    ok("exit_term_gone_in_v2", r2b == r2a, [r2a, r2b])
    pend += ["c1", "c2", "c3", "tram_x"]
    r2c = D.rl_reward_raw()
    ok("backlog_lowers_v2_by_1_each_cars_only", r2c == r2b - 3, [r2b, r2c])
    zf.n_tram = 1; zf.n_in += 1
    r2d = D.rl_reward_raw()
    ok("tram_weight_unchanged", r2d == r2c - 1 - 29, [r2c, r2d])

    # deadlock-termination unit tests
    from rp_env import RPEnv
    E = RPEnv.__new__(RPEnv)
    det = types.SimpleNamespace(last_car_arrival=100.0, cars=15, back=5)
    det.cars_in_network = lambda: det.cars
    det.backlog = lambda: det.back
    E.ep = types.SimpleNamespace(det=det, t=399.0)
    a = E.deadlocked()
    E.ep.t = 400.0
    b = E.deadlocked()
    det.back = 4
    c = E.deadlocked()
    ok("deadlock_rule_300s_and_20veh", (a, b, c) == (False, True, False), [a, b, c])
    tot, n_rem = RPEnv.deadlock_penalty(-2.0, 1000.0)
    ok("deadlock_penalty", n_rem == 520 and tot == -2.0 - 2.0 * 520, [tot, n_rem])
    tot, n_rem = RPEnv.deadlock_penalty(-2.0, 3598.0)
    ok("deadlock_penalty_ceil", n_rem == 1, n_rem)
    res["all_pass"] = all(v["pass"] for v in res.values() if isinstance(v, dict))
    return res


# ═════════════════════════════════════════════════════════════════════════════ scripted
def scripted_episode(policy: str, density="1x", seed=101, window="0809", design="v2",
                     enforce=True):
    import diag_core as D
    import rp_demand
    from rp_episode import RPEpisode
    assert seed not in EVAL_SEEDS
    dem = rp_demand.demand_file("main", density, seed)
    ctrl = D.Scripted(policy, seed=7)
    ep = RPEpisode("main", [dem, str(C.TRAM_FILES[window])], sumo_seed=seed, demand_file=dem,
                   design=design, maxred_enforce=enforce)
    ep.start()
    while ep.advance():
        m = ep.sched.mask()
        ep.sched.apply(int(ctrl.decide(m, ep.sched.state(), ep.det)), ep.t)
    row = ep.finish()
    served = {}
    for g in ep.sched.greens:
        served[g["phase"]] = served.get(g["phase"], 0) + 1
    keys = ["car_e3", "tram_delay", "gridlock", "n_arrived_cars", "n_scheduled_cars",
            "force_firings", "delay_backlog", "coll_normal", "coll_internal", "teleports"]
    out = {"policy": policy, "design": design, "maxred_enforced": int(enforce), **{k: row[k] for k in keys},
           "greens_per_phase": served}
    if design == "v2":
        out.update({k: row[k] for k in row if k.startswith("maxred_firings") or k == "backlog_end"})
        out["firing_events_first5"] = ep.sched.maxred_events[:5]
    return out


# ═════════════════════════════════════════════════════════════════════════════ invariance
def invariance(v1_dir: Path, v2_dir: Path) -> dict:
    tags = sorted(p.name[:-5] for p in v2_dir.glob("*.done"))
    out = {"episodes": len(tags), "rows_v1_fields_equal": 0, "greens_byte_equal": 0,
           "enforced_firings_total": 0, "shadow_points_total": 0, "shadow_differs_total": 0,
           "mismatches": [], "per_controller": {}}
    for t in tags:
        a = next(csv.DictReader(open(v1_dir / f"{t}.csv")))
        b = next(csv.DictReader(open(v2_dir / f"{t}.csv")))
        eq = all(a[k] == b.get(k) for k in a)
        ge = (v1_dir / f"{t}_greens.csv").read_bytes() == (v2_dir / f"{t}_greens.csv").read_bytes()
        out["rows_v1_fields_equal"] += eq
        out["greens_byte_equal"] += ge
        if not (eq and ge):
            out["mismatches"].append({"tag": t, "row": eq, "greens": ge,
                                      "fields": [k for k in a if a[k] != b.get(k)]})
        out["enforced_firings_total"] += int(b["maxred_firings"])
        out["shadow_points_total"] += int(b["maxred_shadow_points"])
        out["shadow_differs_total"] += int(b["maxred_shadow_differs"])
        pc = out["per_controller"].setdefault(b["controller"], {"episodes": 0, "shadow_points": 0,
                                                                "shadow_differs": 0,
                                                                "episodes_with_shadow": 0,
                                                                "episodes_action_would_differ": 0})
        pc["episodes"] += 1
        pc["shadow_points"] += int(b["maxred_shadow_points"])
        pc["shadow_differs"] += int(b["maxred_shadow_differs"])
        pc["episodes_with_shadow"] += int(int(b["maxred_shadow_points"]) > 0)
        pc["episodes_action_would_differ"] += int(int(b["maxred_shadow_differs"]) > 0)
    out["pass"] = (out["episodes"] > 0 and out["rows_v1_fields_equal"] == out["episodes"]
                   and out["greens_byte_equal"] == out["episodes"] and out["enforced_firings_total"] == 0)
    return out


# ═════════════════════════════════════════════════════════════════════════════ obs
GROUPS = {"lane_density[7-13]": range(0, 7), "lane_queue[14-20]": range(7, 14),
          "bahaN_lane_dens_queue[7,14]": (0, 7), "bahaS_lane_dens_queue[11,18]": (4, 11),
          "bahaN_upstream[21-22]": (14, 15), "bahaS_upstream[23-24]": (16, 17)}


def obs_child(model_path: str, density: str, seed: int, out_json: str):
    """One v1 health episode of a v1 model; per decision the v1 and v2 normalised count
    features computed from the same state."""
    import torch as th
    th.set_num_threads(1)
    from rp_masked_dqn import RPMaskedDQN
    import rp_demand
    from rp_episode import RPEpisode
    from tls_env import CAR_LANE_ORDER
    model = RPMaskedDQN.load(model_path, device="cpu")
    dem = rp_demand.demand_file("main", density, seed)
    ep = RPEpisode("main", [dem, str(C.TRAM_FILES["0809"])], sumo_seed=seed, demand_file=dem)
    ep.start()
    ep.det._init_v2_caps()                                    # v2 normalisers (read-only)
    v1c, v2c = [], []
    while ep.advance():
        m = ep.sched.mask(); st = ep.sched.state()
        obs = ep.det.rl_observation(st["cur"], st["elapsed"])   # v1 observation (drives the model)
        raw = ep.det.count_features_raw()
        v1c.append([float(x) for x in obs[7:25]])
        v2c.append(ep.det.count_features_v2(raw))
        # consistency: the v1 obs from the same raw counts (lane cap = length/7.5, passenger-only)
        a, _ = model.predict(obs, deterministic=True, action_mask=m)
        ep.sched.apply(int(a), ep.t)
    row = ep.finish()
    json.dump({"v1": v1c, "v2": v2c, "gridlock": row["gridlock"], "car_e3": row["car_e3"],
               "lanes": CAR_LANE_ORDER}, open(out_json, "w"))


def obs_summary(files) -> dict:
    v1, v2 = [], []
    for f in files:
        d = json.load(open(f))
        v1 += d["v1"]; v2 += d["v2"]
    v1, v2 = np.array(v1), np.array(v2)
    out = {"decisions": int(len(v1))}
    for g, idx in GROUPS.items():
        idx = list(idx)
        out[g] = {"v1_any_at_clip": round(float((v1[:, idx] >= 1.0 - 1e-6).any(axis=1).mean()), 4),
                  "v2_any_at_clip": round(float((v2[:, idx] >= 1.0 - 1e-6).any(axis=1).mean()), 4)}
    out["all_count_features"] = {
        "v1_any_at_clip": round(float((v1 >= 1.0 - 1e-6).any(axis=1).mean()), 4),
        "v2_any_at_clip": round(float((v2 >= 1.0 - 1e-6).any(axis=1).mean()), 4)}
    return out


# ═════════════════════════════════════════════════════════════════════════════ reward (D4)
def branch_child(dens, seed, actions_file, t0, a0, H, out_json):
    """d4_branch._branch with BOTH rewards recorded at every decision (v1 dynamics, MP-headlink
    continuation). True waiting = Σ_s (halting cars + backlog) over the horizon."""
    import traci
    import diag_core as D
    sig1 = json.load(open(C.RES / "sigma.json"))["sigma"]
    sig2 = json.load(open(C.RES / "sigma_v2.json"))["sigma"]
    actions = json.load(open(actions_file))
    dem, tram = D.eval_files(dens, seed)
    cont = D.build("mp:headlink")
    ep = D.TraceEpisode("main", [dem, tram], sumo_seed=seed, demand_file=dem)
    ep.start()
    k = 0
    while ep.advance():
        m = ep.sched.mask()
        t, a, _, _ = actions[k]
        assert ep.t == t, (ep.t, t)
        if t >= t0:
            break
        ep.sched.apply(a, ep.t)
        k += 1
    assert m[a0] > 0.5
    tstart = ep.t
    ep.sched.apply(a0, ep.t)
    r1s, r2s = [], []
    wait_s = back_s = 0
    while True:
        due = False
        while ep.t < min(C.SIM_SECONDS, tstart + H):
            traci.simulationStep()
            ep.t = float(traci.simulation.getTime())
            ep.det.tick(ep.t)
            ep.col.step(ep.t)
            wait_s += sum(1 for v in traci.vehicle.getIDList()
                          if not v.startswith("tram") and traci.vehicle.getSpeed(v) < 0.1)
            back_s += sum(1 for v in traci.simulation.getPendingVehicles() if not v.startswith("tram"))
            if ep.sched.tick(ep.t):
                due = True
                break
        if not due:
            break
        r1s.append(ep.det.rl_reward_raw())                    # v1 (design v1 detector)
        r2s.append(ep.det.rl_reward_raw_v2())                 # v2 formula, same state
        m = ep.sched.mask()
        ep.sched.apply(int(cont.decide(m, ep.sched.state(), ep.det)), ep.t)
    traci.close()
    G1 = sum(0.99 ** i * r / sig1 for i, r in enumerate(r1s))
    G2 = sum(0.99 ** i * r / sig2 for i, r in enumerate(r2s))
    json.dump({"t0": tstart, "action": C.PHASES[a0], "G_v1": G1, "G_v2": G2, "n_dec": len(r1s),
               "halt_veh_s": wait_s, "backlog_veh_s": back_s, "true_wait_veh_s": wait_s + back_s},
              open(out_json, "w"))


def spearman(x, y):
    from scipy.stats import spearmanr
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return float(spearmanr(x, y).correlation)


# ═════════════════════════════════════════════════════════════════════════════ deadlock
def deadlock_test(seed=4101) -> dict:
    """A Meltem-only scripted policy on a v2 TRAINING episode with max-red disabled (test only,
    so that it can deadlock) through SB3's DummyVecEnv and the v2 replay buffer."""
    from gymnasium.spaces import Box, Discrete
    from stable_baselines3.common.vec_env import DummyVecEnv
    import diag_core as D
    from rp_env import RPEnv
    from rp_masked_dqn import MaskReplayBuffer
    sig2 = json.load(open(C.RES / "sigma_v2.json"))["sigma"]
    holder = {}

    def make():
        e = RPEnv(sigma=sig2, train=True, seed=seed, design="v2", maxred_enforce=False,
                   deadlock_termination=True)        # withdrawn rule, enabled for the test only
        holder["env"] = e
        return e
    venv = DummyVecEnv([make])
    env = holder["env"]
    rb = MaskReplayBuffer(1000, Box(0.0, 1.0, (C.OBS_DIM,), np.float32), Discrete(5), device="cpu",
                          n_envs=1, handle_timeout_termination=True)
    obs = venv.reset()
    ctrl = D.Scripted("skip_P3P4", seed=7)
    steps, last = 0, None
    while True:
        m = env.action_masks()
        a = int(ctrl.decide(m, env.ep.sched.state(), env.ep.det))
        t_before = env.ep.t
        det = env.ep.det
        nobs, r, done, infos = venv.step(np.array([a]))
        steps += 1
        rb.add(obs, infos[0].get("terminal_observation", nobs)[None] if done[0] else nobs,
               np.array([[infos[0]["executed_action"]]]), r, done, infos)
        obs = nobs
        if done[0]:
            last = {"reward": float(r[0]), "info": infos[0], "t_before": t_before}
            break
    le = env.last_episode
    res = {"level": le.get("level"), "demand_seed": le.get("demand_seed"),
           "terminated_deadlock": le.get("terminated_deadlock"), "deadlock_t": le.get("deadlock_t"),
           "deadlock_n_rem": le.get("deadlock_n_rem"), "steps": steps,
           "reward_scaled_before_penalty": le.get("deadlock_reward_raw_scaled"),
           "terminal_reward": last["reward"],
           "timelimit_truncated_flag": bool(last["info"].get("TimeLimit.truncated", False)),
           "n_arrived": le.get("n_arrived_cars"), "n_scheduled": le.get("n_scheduled_cars"),
           "backlog_end": le.get("backlog_end"), "gridlock": le.get("gridlock")}
    # replay buffer: the terminal transition is stored with done=1, timeout=0 -> no bootstrap
    idx = (rb.pos - 1) % rb.buffer_size
    res["rb_done"] = float(rb.dones[idx, 0])
    res["rb_timeout"] = float(rb.timeouts[idx, 0])
    res["rb_reward"] = float(rb.rewards[idx, 0])
    exp_total = res["reward_scaled_before_penalty"] * (1 + res["deadlock_n_rem"]) \
        if res["deadlock_n_rem"] is not None else None
    res["pass"] = bool(res["terminated_deadlock"] == 1 and not res["timelimit_truncated_flag"]
                       and res["rb_done"] == 1.0 and res["rb_timeout"] == 0.0
                       and exp_total is not None and abs(res["terminal_reward"] - exp_total) < 1e-6
                       and abs(res["rb_reward"] - exp_total) < 1e-3
                       and res["deadlock_n_rem"] == math.ceil((3600 - res["deadlock_t"]) / 5))
    venv.close()
    return res


# ═════════════════════════════════════════════════════════════════════════════ train
def train_cmd(out: Path, arm: str, steps=10_000, design="v2", ckpt=2500):
    return [sys.executable, str(HERE / "rp_train.py"), "--seed", "4101", "--steps", str(steps),
            "--ckpt-interval", str(ckpt), "--out-dir", str(out), "--arm", arm, "--design", design]


def train_tests(work: Path, kill_points=(("eps", 8), ("eps", 12), ("faithful", 8), ("faithful", 12))) -> dict:
    import rp_phase_b_tests as PT
    work.mkdir(parents=True, exist_ok=True)
    pids = work / "pids.txt"
    names = PT.CKS

    def start(cmd, log):
        lg = open(log, "a")
        p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, cwd=str(HERE))
        with open(pids, "a") as f:
            f.write(f"{p.pid} {log.name}\n")
        return p, lg

    def wait_all(ps):
        return [(p.wait(), lg.close())[0] for p, lg in ps]

    res = {"started": time.strftime("%Y-%m-%d %H:%M:%S")}
    t0 = time.time()
    # wave 1: eps alone (1 worker)
    wait_all([start(train_cmd(work / "eps_A", "eps"), work / "eps_A.log")])
    res["eps_A_s"] = round(time.time() - t0, 1)
    # wave 2: 4 concurrent eps copies (4 workers)
    t1 = time.time()
    wait_all([start(train_cmd(work / f"eps_c{i}", "eps"), work / f"eps_c{i}.log") for i in range(1, 5)])
    res["eps_par4_s"] = round(time.time() - t1, 1)
    # wave 3: faithful twice + v1 faithful smoke (v1 reproducibility) concurrently
    wait_all([start(train_cmd(work / "faithful_A", "faithful"), work / "faithful_A.log"),
              start(train_cmd(work / "faithful_B", "faithful"), work / "faithful_B.log"),
              start(train_cmd(work / "v1_faithful_smoke", "faithful", design="v1"),
                    work / "v1_faithful_smoke.log")])
    det = {f"eps_A_vs_c{i}": PT.compare_runs(work / "eps_A", work / f"eps_c{i}", names) for i in range(1, 5)}
    det["eps_c1_vs_c2"] = PT.compare_runs(work / "eps_c1", work / "eps_c2", names)
    det["faithful_A_vs_B"] = PT.compare_runs(work / "faithful_A", work / "faithful_B", names)
    res["determinism"] = {"runs": det, "pass": all(v["identical"] for v in det.values())}
    res["eps_vs_faithful_differ"] = not PT.compare_runs(work / "eps_A", work / "faithful_A", names)["hashes_equal"]
    # v1 smoke vs the Phase A Mac reference (v1 path untouched)
    ref = json.load(open(RL / "cloud" / "reference" / "smoke_reference.json"))["policy_params_sha256"]
    hv1 = PT.hashes(work / "v1_faithful_smoke", names)
    ref_log = PT.rows(RL / "cloud" / "reference" / "train_log.csv")
    res["v1_smoke_reproduces_reference"] = {
        "hashes_equal": all(ref[n] == hv1[n] for n in names),
        "train_log_equal_excl_wall": ref_log == PT.rows(work / "v1_faithful_smoke" / "train_log.csv")}
    res["v1_smoke_reproduces_reference"]["pass"] = all(res["v1_smoke_reproduces_reference"].values())

    # wave 4: kill-and-resume, all cases concurrently (<= 4 processes)
    def resume_case(arm, k):
        rb = work / f"resume_{arm}_k{k}"
        p, lg = start(train_cmd(rb, arm), work / f"resume_{arm}_k{k}_part1.log")
        tl = rb / "train_log.csv"
        while (sum(1 for _ in open(tl)) - 1 if tl.exists() else 0) < k and p.poll() is None:
            time.sleep(0.5)
        time.sleep(3.0)
        killed = {"episodes_logged": sum(1 for _ in open(tl)) - 1, "rc_before_kill": p.poll()}
        os.kill(p.pid, signal.SIGKILL)
        p.wait(); lg.close()
        wait_all([start(train_cmd(rb, arm), work / f"resume_{arm}_k{k}_part2.log")])
        rl = [l.strip() for l in open(work / f"resume_{arm}_k{k}_part2.log") if l.startswith("resume")]
        ts = int(rl[0].split("num_timesteps=")[1].split()[0]) if rl else None
        ref = work / ("eps_A" if arm == "eps" else "faithful_A")
        r = {"arm": arm, "kill_after_episodes": k, "killed_at": killed,
             "resume_line": rl[0] if rl else None, "resume_timesteps": ts,
             "resume_mod_train_freq": (ts % 4) if ts is not None else None,
             **PT.compare_runs(ref, rb, names)}
        r["pass"] = bool(r["identical"] and ts is not None)
        return r
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        rs = list(ex.map(lambda c: resume_case(*c), kill_points))
    res["resume"] = {f"{c[0]}_k{c[1]}": r for c, r in zip(kill_points, rs)}
    res["resume_pass"] = all(r["pass"] for r in rs)
    # v2 logs: invalid greedy actions after warm-up (the exact mask is used in training)
    inval = {}
    for d in ("eps_A", "faithful_A"):
        al = list(csv.DictReader(open(work / d / "action_log.csv")))
        inval[d] = sum(int(r["n_invalid_chosen"]) for r in al if int(r["n_warmup"]) == 0)
    res["invalid_greedy_after_warmup"] = inval
    tl = list(csv.DictReader(open(work / "eps_A" / "train_log.csv")))
    res["eps_A_train_summary"] = {"episodes": len(tl),
                                  "terminated_deadlock": sum(int(r["terminated_deadlock"]) for r in tl),
                                  "maxred_firings": sum(int(r["maxred_firings"]) for r in tl),
                                  "gridlock": sum(int(r["gridlock"]) for r in tl)}
    res["pass"] = bool(res["determinism"]["pass"] and res["resume_pass"]
                       and res["v1_smoke_reproduces_reference"]["pass"]
                       and all(v == 0 for v in inval.values()))
    res["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return res


# ═════════════════════════════════════════════════════════════════════════════ main
def _par(jobs, fn, workers=4):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(fn, jobs))


def main():
    cmd = sys.argv[1]
    if cmd == "unit":
        r = unit_tests(); dump("unit.json", r)
        print(json.dumps({k: v["pass"] if isinstance(v, dict) else v for k, v in r.items()}, indent=1))
        sys.exit(0 if r["all_pass"] else 1)
    if cmd == "scripted":
        pols = ["skip_P3P4", "skip_P3"]
        jobs = [(p, "v2", True) for p in pols] + [(p, "v1", False) for p in pols]
        rows = _par(jobs, lambda j: json.loads(subprocess.run(
            [sys.executable, __file__, "_scripted", *map(str, j)], capture_output=True, text=True,
            cwd=str(HERE)).stdout.strip().splitlines()[-1]))
        dump("scripted.json", rows)
        for r in rows:
            print(r)
        sys.exit(0 if all(r["gridlock"] == 0 for r in rows if r["design"] == "v2") else 1)
    if cmd == "_scripted":
        print(json.dumps(scripted_episode(sys.argv[2], design=sys.argv[3], enforce=sys.argv[4] == "True"),
                         default=str))
        return
    if cmd == "invariance":
        r = invariance(Path(sys.argv[2]), Path(sys.argv[3])); dump(f"invariance_{sys.argv[4]}.json", r)
        print(json.dumps({k: v for k, v in r.items() if k != "mismatches"}, indent=1),
              "mismatches:", r["mismatches"][:5])
        sys.exit(0 if r["pass"] else 1)
    if cmd == "obs":
        models = dict(a.split("=") for a in sys.argv[2:])      # name=path
        work = SCR / "obs"; work.mkdir(parents=True, exist_ok=True)
        jobs = [(n, p, d, s) for n, p in models.items() for d in ("1x", "2x", "3x") for s in (101, 102)]

        def one(j):
            n, p, d, s = j
            f = work / f"{n}_{d}_{s}.json"
            if not f.exists():
                subprocess.run([sys.executable, __file__, "_obs", p, d, str(s), str(f)],
                               capture_output=True, text=True, cwd=str(HERE))
            return f
        files = _par(jobs, one)
        res = {"models": list(models), "episodes": len(files), "pooled": obs_summary(files),
               "per_model": {n: obs_summary([f for f in files if f.name.startswith(n + "_")]) for n in models}}
        dump("obs_clip.json", res)
        print(json.dumps(res["pooled"], indent=1))
        return
    if cmd == "_obs":
        return obs_child(sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5])
    if cmd == "reward":
        # args: <base_spec> <density> <seed> <actions_json> <t1,t2,...> [H]
        spec, dens, seed, af, times = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6]
        H = float(sys.argv[7]) if len(sys.argv) > 7 else 600.0
        actions = json.load(open(af))
        work = SCR / "reward"; work.mkdir(parents=True, exist_ok=True)
        jobs = []
        for t0 in sorted(float(x) for x in times.split(",")):
            d = next(x for x in actions if x[0] >= t0)
            for a in [i for i in range(5) if d[2][i] == "1"]:
                jobs.append((d[0], a))

        def one(j):
            t0, a = j
            f = work / f"{spec.replace(':', '-')}_{dens}_{seed}_{int(t0)}_{a}.json"
            if not f.exists():
                r = subprocess.run([sys.executable, __file__, "_branch", dens, str(seed), af, str(t0),
                                    str(a), str(H), str(f)], capture_output=True, text=True, cwd=str(HERE))
                if r.returncode:
                    return {"t0": t0, "action": a, "error": r.stderr[-300:]}
            return json.load(open(f))
        rows = _par(jobs, one)
        rows = [{"base": spec, "density": dens, "seed": seed, **r} for r in rows]
        states = {}
        for r in rows:
            states.setdefault(r["t0"], []).append(r)
        summ = []
        for t0, rs in sorted(states.items()):
            neg_wait = [-x["true_wait_veh_s"] for x in rs]
            summ.append({"base": spec, "t0": t0, "n_actions": len(rs),
                         "spearman_G_v1_vs_neg_wait": spearman([x["G_v1"] for x in rs], neg_wait),
                         "spearman_G_v2_vs_neg_wait": spearman([x["G_v2"] for x in rs], neg_wait)})
        name = f"reward_branch_{spec.replace(':', '-').split('/')[-1]}_{dens}_{seed}"
        wcsv(OUT / f"{name}.csv", rows)
        dump(f"{name}_spearman.json", summ)
        for s in summ:
            print(s)
        return
    if cmd == "_branch":
        return branch_child(sys.argv[2], int(sys.argv[3]), sys.argv[4], float(sys.argv[5]),
                            int(sys.argv[6]), float(sys.argv[7]), sys.argv[8])
    if cmd == "deadlock":
        r = deadlock_test(); dump("deadlock.json", r)
        print(json.dumps(r, indent=1, default=str))
        sys.exit(0 if r["pass"] else 1)
    if cmd == "train":
        r = train_tests(SCR / "train"); dump("train_determinism_resume.json", r)
        print(json.dumps({k: (v.get("pass") if isinstance(v, dict) and "pass" in v else v)
                          for k, v in r.items()}, indent=1, default=str))
        sys.exit(0 if r["pass"] else 1)
    raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()

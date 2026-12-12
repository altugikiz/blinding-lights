"""
test_v3.py — fast unit tests of the v3 forced actuated green (PREREGISTRATION Amendment 5).
EXPLORATORY. No SUMO process: the scheduler runs against a fake detector and a stubbed TraCI.

Covers, at unit level:
  (b) a forced green extends past 8 s while the replica's detector reports demand, and ends by
      gap-out or exactly at max green;
  (c) during an extension the mask is {hold} only (every other action incl. PT masked);
  precedence (60 s tram force > extension > max-red of another phase), flag validation, the
  replica parameters come from frozen_baselines.yaml, flag off = v2 mask, and the v3 seed guard.
The SUMO-level tests (a)-(e) are in v3_tests.py.

Run: rl/venv/bin/python -m pytest -q rl/real_plan_study/v3/test_v3.py
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v3_episode as V                               # noqa: E402  (sets sys.path)
import rp_config as C                                # noqa: E402


class FakeDet:
    """Detector stub: zone demand per phase, replica detector gap per phase, tram state."""

    def __init__(self):
        self.demand = {p: 0 for p in C.PHASES}
        self.gap = {p: 1e9 for p in C.PHASES}        # seconds since the last 20 m crossing
        self.wait = 0.0
        self.detected = False
        self.gap_reads = []

    def tram_detected(self):
        return self.detected

    def tram_max_wait(self):
        return self.wait

    def phase_demand(self, p):
        return self.demand[p]

    def seconds_since_crossing(self, p, d):
        self.gap_reads.append((p, d))
        return self.gap[p]


def make_sched(forced_green="actuated", enforce=True):
    import rp_scheduler
    rp_scheduler.traci = types.SimpleNamespace(trafficlight=types.SimpleNamespace(
        setPhase=lambda *a: None, setPhaseDuration=lambda *a: None,
        setProgram=lambda *a: None, getProgram=lambda *a: None))
    plan = {"index": {n: (0, "") for n in
                      C.PHASES + [f"{x}:{a}->{b}" for x in ("Y", "AR") for a in C.PHASES for b in C.PHASES]},
            "program": "x"}
    det = FakeDet()
    return rp_scheduler.Scheduler(plan, det, design="v2", maxred_enforce=enforce,
                                  forced_green=forced_green), det


def to_decision(s, t):
    while True:
        t += 1
        if s.tick(t):
            return t


def force_p3(s, det):
    """From t = 0 (P1 green): make P3 overdue at the first decision, apply the enforced switch
    and run the transition to P3's first decision point (8 s of green). Returns t."""
    det.demand.update(P1=5, P2=5, P3=5, P4=5)
    t = to_decision(s, 0)                    # t = 8, P1 green
    s.last_end[2] = t - C.MAXRED_R["P3"] - 1 # P3 overdue by 1 s; P2/P4 not overdue
    s.last_end[1] = s.last_end[3] = t
    m = s.mask()
    assert m.tolist() == [0, 0, 1, 0, 0] and s.maxred_now == 2
    s.apply(2, t)
    assert s.fx == 2 and s.fx_starts == 1
    t = to_decision(s, t)                    # Y 3 s + AR 3 s + 8 s green
    assert s.cur == 2 and s.elapsed == 8
    return t


@pytest.mark.req("FR-07", "FR-11")
def test_replica_parameters_are_the_frozen_ones():
    assert C.replica_extension_params() == (3.0, 20.0)
    s, _ = make_sched()
    assert (s.fx_rule.g_p, s.fx_rule.d_det) == (3.0, 20.0)
    assert s.fx_rule.name == "replica_g3_d20"


@pytest.mark.req("FR-03", "FR-07", "FR-09", "FR-11")
def test_extension_past_min_green_then_gap_out():
    s, det = make_sched()
    t = force_p3(s, det)
    det.gap["P3"] = 1.0                      # a vehicle crossed 1 s ago -> extend
    for expect_elapsed in (8, 13, 18):
        assert s.elapsed == expect_elapsed
        m = s.mask()
        assert m.tolist() == [0, 0, 1, 0, 0] and s.fx_hold_now   # (c) hold only
        s.apply(2, t)
        t = to_decision(s, t)
    det.gap["P3"] = 3.0                      # g_p = 3: not < 3 -> gap-out at 23 s
    m = s.mask()
    assert s.elapsed == 23 and s.fx is None and not s.fx_hold_now
    assert m.tolist() == [1, 1, 1, 1, 0]     # ordinary v2 mask (hold valid, 23 < 30)
    assert s.fx_end["gap"] == 1 and s.fx_ext_points == 3
    assert s.fx_log == [{"phase": "P3", "start": s._green_start, "actuated_s": 23, "end": "gap",
                         "extensions": 3}]
    assert ("P3", 20.0) in det.gap_reads


@pytest.mark.req("FR-03", "FR-11")
def test_extension_stops_exactly_at_max_green():
    s, det = make_sched()
    t = force_p3(s, det)
    det.gap["P3"] = 0.0                      # continuous demand
    held = []
    while True:
        m = s.mask()
        if not s.fx_hold_now:
            break
        held.append(s.elapsed)
        s.apply(2, t)
        t = to_decision(s, t)
    assert held == [8, 13, 18, 23, 28]       # schedule: 8 s, every 5 s, last step shortened
    assert s.elapsed == C.MAX_GREEN["P3"] == 30
    assert s.fx_end["max"] == 1 and s.fx is None
    assert m[2] == 0 and m.tolist() == [1, 1, 0, 1, 0]   # at max, hold invalid (as v2)


@pytest.mark.req("FR-07", "FR-11")
def test_no_extension_when_no_detector_demand():
    s, det = make_sched()
    force_p3(s, det)
    m = s.mask()                             # gap 1e9: gap-out at the first decision (8 s)
    assert s.fx is None and s.fx_end["gap"] == 1 and s.fx_ext_points == 0
    assert m.tolist() == [1, 1, 1, 1, 0]


@pytest.mark.req("FR-10")
def test_flag_off_is_the_v2_mask():
    s, det = make_sched(forced_green="fixed")
    det.demand.update(P1=5, P2=5, P3=5, P4=5)
    t = to_decision(s, 0)
    s.last_end[2] = t - C.MAXRED_R["P3"] - 1
    s.last_end[1] = s.last_end[3] = t
    s.mask(); s.apply(2, t)
    to_decision(s, t)
    det.gap["P3"] = 0.0
    m = s.mask()
    assert not s.fx_on and s.fx is None and not s.fx_hold_now
    assert m.tolist() == [1, 1, 1, 1, 0] and det.gap_reads == []


@pytest.mark.req("FR-09")
def test_inert_without_enforcement():
    s, det = make_sched(enforce=False)       # baseline shadow mode
    assert not s.fx_on and s.fx_rule is None


@pytest.mark.req("FR-06", "FR-11")
def test_tram_force_has_precedence_and_ends_forced_green():
    s, det = make_sched()
    t = force_p3(s, det)
    det.gap["P3"] = 0.0
    det.wait = 60.0                          # 60 s tram force
    m = s.mask()
    assert m.tolist() == [0, 0, 0, 0, 1] and not s.fx_hold_now and s.forced_now
    s.apply(C.PT, t)
    assert s.fx is None and s.fx_end["tram_force"] == 1


@pytest.mark.req("FR-09", "FR-11")
def test_other_overdue_phase_is_deferred_during_extension():
    s, det = make_sched()
    t = force_p3(s, det)
    det.gap["P3"] = 0.0
    s.last_end[3] = s.now - C.MAXRED_R["P4"] - 5   # P4 overdue now
    m = s.mask()
    assert m.tolist() == [0, 0, 1, 0, 0] and s.fx_hold_now and s.maxred_now is None
    firings = s.maxred_firings
    s.apply(2, t)
    assert s.maxred_firings == firings       # deferred, not fired
    t = to_decision(s, t)
    det.gap["P3"] = 9.0                      # gap-out -> max-red of P4 applies now
    m = s.mask()
    assert m.tolist() == [0, 0, 0, 1, 0] and s.maxred_now == 3 and s.fx is None


@pytest.mark.req("FR-11")
def test_free_green_is_not_actuated():
    s, det = make_sched()
    det.demand.update(P1=5, P2=5, P3=5, P4=5)
    t = to_decision(s, 0)
    s.mask(); s.apply(1, t)                  # agent's own switch to P2 (no max-red)
    t = to_decision(s, t)
    det.gap["P2"] = 0.0
    m = s.mask()
    assert s.fx is None and not s.fx_hold_now and m.tolist() == [1, 1, 1, 1, 0]


@pytest.mark.req("FR-11")
def test_episode_end_closes_forced_green():
    s, det = make_sched()
    t = force_p3(s, det)
    s.finish(t)
    assert s.fx_end["episode_end"] == 1 and s.fx_summary()["fx_starts"] == 1


@pytest.mark.req("FR-11")
def test_flag_validation():
    import rp_scheduler
    with pytest.raises(AssertionError):
        rp_scheduler.Scheduler({}, FakeDet(), design="v1", forced_green="actuated")
    with pytest.raises(AssertionError):
        rp_scheduler.Scheduler({}, FakeDet(), design="v2", forced_green="bogus")


@pytest.mark.req("FR-10", "FR-11")
def test_masked_dqn_exploration_draws_only_the_forced_hold():
    """(c) for training: eps-arm exploration draws among VALID actions of the exact mask."""
    import numpy as np
    import gymnasium as gym
    from rp_masked_dqn import RPMaskedDQN

    class E(gym.Env):
        observation_space = gym.spaces.Box(0.0, 1.0, shape=(C.OBS_DIM,), dtype=np.float32)
        action_space = gym.spaces.Discrete(5)

        def reset(self, seed=None, options=None):
            return np.zeros(C.OBS_DIM, np.float32), {}

        def step(self, a):
            return np.zeros(C.OBS_DIM, np.float32), 0.0, False, False, {}

    m = RPMaskedDQN("MlpPolicy", E(), seed=0, learning_starts=0)
    m.arm, m.design = "eps", "v2"
    m.exploration_rate = 1.0
    hold = np.array([0, 0, 1, 0, 0], np.float32)
    m.mask_fn = lambda: hold
    obs = np.zeros((1, C.OBS_DIM), np.float32)
    acts = {int(m.predict(obs, deterministic=False)[0][0]) for _ in range(200)}
    assert acts == {2}


@pytest.mark.req("FR-12")
def test_seed_guard_refuses_phase_c_eval_seeds_always():
    for s in (10001, 10020):
        with pytest.raises(V.SeedError):
            V.check_seed(s, dry_run=True)
        with pytest.raises(V.SeedError):
            V.check_seed(s, dry_run=False)


@pytest.mark.req("FR-12")
def test_seed_guard_dry_run_refuses_high_seeds():
    for s in (20001, 1_100_005, 10000):
        with pytest.raises(V.SeedError):
            V.check_seed(s, dry_run=True)
    V.check_seed(101, dry_run=True)

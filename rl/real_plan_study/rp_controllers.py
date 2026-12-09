"""
rp_controllers.py — controllers of the real-plan study (PREREGISTRATION §4, Amendment 1).

Interface: decide(mask, state, det) -> action index in {0..4} with mask[action] == 1.
  mask : from the shared Scheduler (min/max green, PT availability, shared 60 s force)
  state: Scheduler.state() — current phase, elapsed green, interrupted phase (no traffic data)
  det  : the shared DetectorInterface — the ONLY source of traffic information
No controller holds a TraCI handle.
"""
from __future__ import annotations

import numpy as np

import rp_config as C


def _next_in_seq(i: int) -> int:
    return C.SEQ[(C.SEQ.index(i) + 1) % 4]


class FixedTime:
    """4d: P1 55 / P2 45 / P3 30 / P4 30 (green ends only at max), sequence P1->P4, no
    skipping; PT inserted on tram detection at the next decision point (after the 8 s
    minimum); afterwards the interrupted phase gets a fresh green."""
    name = "fixed"
    loop_distances = ()

    def reset(self):
        pass

    def decide(self, mask, state, det):
        cur = state["cur"]
        if cur == C.PT:
            return C.PT if mask[C.PT] else state["interrupted"]
        if mask[C.PT]:
            return C.PT
        if mask[cur]:
            return cur
        return _next_in_seq(cur)


class MunicipalReplica:
    """4b: fully actuated, sequence P1->P2->P3->P4. At each decision point a vehicle phase is
    extended iff a vehicle crossed one of its virtual point detectors (d_det m upstream of the
    stop line) within the last g_p seconds; max green is absolute. When the sequence reaches a
    phase with 0 vehicles in its 200 m zone, the phase is skipped (if all four are empty, the
    current phase is held when allowed). PT is inserted when a tram is detected (next decision
    point after the minimum green); afterwards the interrupted phase gets a fresh green."""

    def __init__(self, g_p: float, d_det: float):
        self.g_p, self.d_det = float(g_p), float(d_det)
        self.name = f"replica_g{int(g_p)}_d{int(d_det)}"
        self.loop_distances = (self.d_det,)

    def reset(self):
        pass

    def _next_with_skip(self, cur, mask, det):
        i = cur
        for _ in range(4):
            i = _next_in_seq(i)
            if mask[i] and det.phase_demand(C.PHASES[i]) > 0:
                return i
        if mask[cur]:
            return cur                                   # all empty: hold
        return _next_in_seq(cur)

    def extends(self, phase: int, det) -> bool:
        """The replica's extension (gap-out) test for vehicle phase index `phase`: a vehicle
        crossed one of the phase's virtual point detectors (d_det m upstream of the stop line)
        within the last g_p seconds. Used by decide() and, unchanged, by the v3 forced actuated
        green of the scheduler (PREREGISTRATION Amendment 5.2)."""
        return det.seconds_since_crossing(C.PHASES[phase], self.d_det) < self.g_p

    def decide(self, mask, state, det):
        cur = state["cur"]
        if cur == C.PT:
            return C.PT if mask[C.PT] else state["interrupted"]
        if mask[C.PT]:
            return C.PT
        if mask[cur] and self.extends(cur, det):
            return cur
        return self._next_with_skip(cur, mask, det)


class MPpTSP:
    """4c: Max-Pressure (headlink or full) over the 4 vehicle phases with the shared min/max
    greens, plus the proactive tram rule of rl/mp_ptsp.py with D = 100 m: while a tram is
    detected, PT is selected at the first valid decision. Ties -> lower phase index."""

    def __init__(self, mode: str = "headlink"):
        self.mode = mode
        self.name = f"mpptsp_{mode}"
        self.loop_distances = ()

    def reset(self):
        pass

    def decide(self, mask, state, det):
        cur = state["cur"]
        if cur == C.PT and mask[C.PT]:
            return C.PT
        if cur != C.PT and mask[C.PT]:
            return C.PT
        s = det.mp_scores(self.mode)
        cand = [i for i in range(4) if mask[i]]
        if not cand:                     # only PT valid (force)
            return C.PT
        return max(cand, key=lambda i: (s[i], -i))


class RandomMasked:
    """Verification only: uniform random among valid actions (seeded)."""

    def __init__(self, seed: int):
        self.rng = np.random.default_rng(seed)
        self.name = "rl_random"
        self.loop_distances = ()

    def reset(self):
        pass

    def decide(self, mask, state, det):
        return int(self.rng.choice(np.flatnonzero(mask > 0.5)))


class RLPolicy:
    """4a at evaluation time: the trained DQN acting on the 31-feature observation with the
    exact scheduler mask applied to its Q-values."""

    def __init__(self, model, name="rl"):
        self.model, self.name = model, name
        self.loop_distances = ()

    def reset(self):
        pass

    def decide(self, mask, state, det):
        obs = det.rl_observation(state["cur"], state["elapsed"])
        a, _ = self.model.predict(obs, deterministic=True, action_mask=mask)
        return int(a)


def build(spec: str, seed: int = 0, model=None):
    """spec: fixed | replica:<g_p>:<d_det> | mp:<headlink|full|approach> | rl_random | rl
    (mp:approach = Amendment 2a descriptive approach-level-only variant)"""
    if spec == "fixed":
        return FixedTime()
    if spec.startswith("replica:"):
        _, g, d = spec.split(":")
        return MunicipalReplica(float(g), float(d))
    if spec.startswith("mp:"):
        return MPpTSP(spec.split(":")[1])
    if spec == "rl_random":
        return RandomMasked(seed)
    if spec == "rl":
        return RLPolicy(model)
    raise ValueError(spec)

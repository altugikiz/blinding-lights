"""
max_pressure.py — Max-Pressure controller (Varaiya 2013).

At each decision step, picks the green phase with the highest zone-pressure score,
using the same 200 m zone definition and pressure formula as the V1 RL reward.

Masking rules (same as DQN / MaskedDQN):
  - min_green not reached → must stay in current phase (no switch allowed)
  - time_in_phase_norm >= 1 (max_green elapsed) → must switch away from current phase

The controller is deliberately STATELESS across episodes; all state is reset in reset().

Reference: Varaiya P. (2013) "Max Pressure Control of a Network of Signalized Intersections."
           Transportation Research Part C, 36, 177-195.
"""

from __future__ import annotations

import numpy as np
import traci

from approach_defs import TARGET_TLS, APPROACHES, TRAM_APPROACHES, GREEN_PHASE_STATES, YELLOW_STATES
from tls_env import ZoneFeatureComputer, MaxGreenEnforcer

from pressure import compute_phase_pressure, N_PHASES


# Phase → approach names served (LEGACY "shared" counting; kept only for the M2
# diagnostic that demonstrates the shared-lane over-counting bug). Each phase gets
# credit for the WHOLE queue of every approach that has ANY green in that phase,
# so phase 1 (Tram+rights) is credited the full baha_north/baha_south queues even
# though it can only discharge their right/straight heads.
PHASE_APPROACHES = {
    0: ["meltem_east", "meltem_west"],
    1: ["baha_north", "baha_south"],
    2: ["baha_north", "baha_south"],
}
PHASE_TRAM_APPROACHES = {
    0: [],
    1: ["tram_t3_0", "tram_t3_1"],
    2: [],
}


class MaxPressureController:
    """
    Max-Pressure controller for TLSEnv.

    Usage:
        mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60, delta_time=5)
        obs, info = env.reset()
        mp.reset()
        while not done:
            action = mp.select_action(traci_client, env)
            obs, reward, done, _, info = env.step(action)
            mp.after_step(traci_client)
    """

    def __init__(
        self,
        zone_m: float = 200.0,
        min_green: int = 10,
        max_green: int = 60,
        delta_time: int = 5,
        n_phases: int = 3,
        mode: str = "headlink",   # "headlink" (fixed) or "shared" (legacy bug)
    ):
        self.zone_m = zone_m
        self.n_phases = n_phases
        self.mode = mode
        self._enforcer = MaxGreenEnforcer(
            max_green=max_green,
            delta_time=delta_time,
            min_green=min_green,
            n_phases=n_phases,
            enforce=True,
        )
        self._zone_feats: ZoneFeatureComputer | None = None
        self._current_phase: int = 0

    def reset(self):
        """Call after env.reset()."""
        self._enforcer.reset()
        self._zone_feats = ZoneFeatureComputer(traci)
        self._zone_feats.initialize()

    def after_step(self, sumo_client=None):
        """Call after env.step() to advance enforcer clock."""
        self._enforcer.update(traci)

    def select_action(self, sumo_client=None, env=None) -> int:
        """
        Returns the phase index with the highest pressure among valid (unmasked) phases.
        Ties broken by lower phase index (deterministic).
        """
        mask = self._enforcer.get_mask()  # float32 (n_phases,)

        # Compute pressure score for each phase
        scores = self._compute_phase_pressures()

        # Apply mask: invalid phases get -inf
        masked_scores = np.where(mask > 0.5, scores, -np.inf)

        # If all masked (shouldn't happen), fall back to current phase
        if np.all(np.isinf(masked_scores)):
            return self._enforcer._last_green_phase or 0

        return int(np.argmax(masked_scores))

    def _compute_phase_pressures(self) -> np.ndarray:
        """Movement-aware phase pressure (see pressure.compute_phase_pressure).
        mode="full" uses the PressLight Def-5.3 per-phase score
        (pressure.mp_full_phase_scores): raw sum over a phase's green movements of
        q_in,m − q_out,m with route-split incoming counts. headlink/shared unchanged."""
        try:
            if self.mode == "full":
                from pressure import mp_full_phase_scores
                scores, _ = mp_full_phase_scores(self.zone_m)
                return scores
            scores, _ = compute_phase_pressure(self.zone_m, mode=self.mode)
            return scores
        except Exception:
            return np.zeros(self.n_phases, dtype=np.float32)

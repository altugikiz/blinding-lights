"""
mp_tsp.py (branch tsp) — Max-Pressure with Tram Signal Priority (MP+TSP).

MP+TSP = the existing MaxPressureController (headlink or full mode, unchanged) with ONE added
layer: the SAME tram-priority rule the RL controller (V2/V3/V4) uses. It reuses, with no
reimplementation:
  - tram detection / wait: ZoneFeatureComputer.tram_max_stopline_wait (tls_env.py) — the exact
    source of the RL obs tram-wait feature: a tram "waits" when within near_m=12 m of its stop
    line on lane 963340892#11_0 (T3:0) or 963340891#3_0 (T3:1) AND speed < 0.1 m/s; the wait
    accumulates delta_time (5 s) per decision while waiting, cleared when it stops waiting;
    the returned value is the max over trams. T_max = 60 s is this accumulated stop-line wait.
  - forcing: tram_mask.tram_service_mask (rl/tram_mask.py) — the exact function the RL env's
    action_masks() calls. When tram_max_wait >= T_max (60 s) AND a switch is allowed (the base
    min/max-green mask has > 1 valid phase, i.e. min_green satisfied), ONLY the tram phase
    (index 1) is valid. Otherwise the base mask is unchanged.

So MP+TSP receives EXACTLY the tram information and the forcing trigger the RL controller has,
and no more. When the RL rule forces phase 1, MP+TSP serves phase 1; otherwise MP+TSP applies
plain Max-Pressure argmax over the min/max-green-valid phases (its own phase-selection logic).
min_green 10 s, max_green (mg40 / mg60), yellow 3 s and decision interval 5 s are MP's existing
MaxGreenEnforcer settings, identical to the RL env.

Driven through evaluation.run_episode exactly like MaxPressureController (kind "mp").
"""
from __future__ import annotations
import numpy as np

from max_pressure import MaxPressureController
from tram_mask import tram_service_mask, PHASE_TRAM

T_MAX = 60.0   # same as RL (PROTOCOL_STAGE2/3/3b/4); fixed, no tuning


class MPTSPController(MaxPressureController):
    def __init__(self, zone_m=200.0, min_green=10, max_green=60, delta_time=5,
                 n_phases=3, mode="headlink"):
        super().__init__(zone_m=zone_m, min_green=min_green, max_green=max_green,
                         delta_time=delta_time, n_phases=n_phases, mode=mode)
        self.delta_time = delta_time   # MaxPressureController keeps it only in the enforcer
        self._wait_state: dict = {}
        self.last_tram_wait: float = 0.0
        self.last_forced: bool = False

    def reset(self):
        super().reset()
        self._wait_state = {}
        self.last_tram_wait = 0.0
        self.last_forced = False

    def select_action(self, sumo_client=None, env=None) -> int:
        base = self._enforcer.get_mask()                      # min/max-green mask (same as RL)
        # tram stop-line wait — identical source/parameters to the RL obs feature
        self.last_tram_wait = self._zone_feats.tram_max_stopline_wait(
            self._wait_state, self.delta_time)                 # near_m=12, speed<0.1 (defaults)
        switch_allowed = float(np.asarray(base).sum()) > 1.0   # == RL tls_env.action_masks()
        mask = tram_service_mask(base, self.last_tram_wait, T_MAX, switch_allowed)
        # forced == the exact tram_service_mask force condition (not merely "one valid phase",
        # which also happens when min_green locks onto phase 1 for non-tram reasons).
        self.last_forced = bool(self.last_tram_wait >= T_MAX and switch_allowed
                                and base[PHASE_TRAM] > 0.5)
        scores = self._compute_phase_pressures()               # MP's own logic (unchanged)
        masked = np.where(np.asarray(mask) > 0.5, scores, -np.inf)
        if np.all(np.isinf(masked)):
            return self._enforcer._last_green_phase or 0
        return int(np.argmax(masked))

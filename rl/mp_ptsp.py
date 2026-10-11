"""
mp_ptsp.py (branch ptsp) — Max-Pressure with PROACTIVE Tram Signal Priority (MP+pTSP).

Subclasses MPTSPController (rl/mp_tsp.py), headlink mode. Adds proactive check-in priority
using the SAME tram approach information the RL observation has (tram_features_v2): a tram's
distance to the stop line on its approach lane = lane.getLength(lane) - getLanePosition(v),
lanes 963340892#11_0 (T3:0) and 963340891#3_0 (T3:1) — identical to rl/tls_env.py.

Rule (fixed, PROTOCOL_PTSP.md):
  - Check-in: a tram is on an approach lane with distance-to-stop-line <= D (per-lane
    geometric threshold; FULL = that lane's length, so "anywhere on the lane").
  - While >=1 tram is checked in: at the first decision where a switch is allowed (min_green
    satisfied; yellow inserted by the env), select phase 1; if phase 1 is already active,
    keep it. (Realised by: when checked in and phase 1 is valid under the enforcer mask,
    return phase 1.)
  - Max green ABSOLUTE: phase 1 is never held beyond max_green. The enforcer mask makes the
    current phase invalid once elapsed >= max_green, so when phase 1 hits max_green it is no
    longer valid and we fall back to the normal MP argmax over the allowed phases; the tram
    stays checked in and phase 1 is re-selected at the next allowed switch.
  - Check-out: a tram that has crossed the stop line / left the approach lane is no longer in
    the lane's vehicle list, so it is not counted — when none is checked in, plain MP argmax.
  - Multiple trams: the lock holds while ANY tram is checked in, still bounded by max_green.
  - The existing >=60 s stop-line force (MPTSPController / tram_mask.tram_service_mask) stays
    active, identical to MP+TSP.
All selections pass through the enforcer mask (min_green / max_green) so check_states() holds.
"""
from __future__ import annotations
import numpy as np

from mp_tsp import MPTSPController, T_MAX
from tram_mask import tram_service_mask, PHASE_TRAM
from approach_defs import TRAM_APPROACHES

TRAM_LANES = (TRAM_APPROACHES["tram_t3_0"]["lane"], TRAM_APPROACHES["tram_t3_1"]["lane"])


class MPPTSPController(MPTSPController):
    def __init__(self, zone_m=200.0, min_green=10, max_green=60, delta_time=5,
                 n_phases=3, mode="headlink", D=100.0):
        super().__init__(zone_m=zone_m, min_green=min_green, max_green=max_green,
                         delta_time=delta_time, n_phases=n_phases, mode=mode)
        self.D = D                       # metres, or "FULL" (per-lane length)
        self.last_checked_in = False

    def _checked_in(self) -> bool:
        """Any tram on an approach lane with distance-to-stop-line <= D (same dist as the RL
        obs: lane.getLength - getLanePosition). FULL => threshold is the lane's own length."""
        s = self._zone_feats._sumo
        for lane in TRAM_LANES:
            try:
                L = s.lane.getLength(lane)
            except Exception:
                continue
            thr = L if self.D == "FULL" else min(float(self.D), L)
            for v in s.lane.getLastStepVehicleIDs(lane):
                try:
                    if (L - s.vehicle.getLanePosition(v)) <= thr:
                        return True
                except Exception:
                    pass
        return False

    def select_action(self, sumo_client=None, env=None) -> int:
        base = self._enforcer.get_mask()
        # inherited >=60 s stop-line force (identical to MP+TSP)
        self.last_tram_wait = self._zone_feats.tram_max_stopline_wait(self._wait_state, self.delta_time)
        switch_allowed = float(np.asarray(base).sum()) > 1.0
        mask = tram_service_mask(base, self.last_tram_wait, T_MAX, switch_allowed)
        self.last_forced = bool(self.last_tram_wait >= T_MAX and switch_allowed and base[PHASE_TRAM] > 0.5)
        checked_in = self._checked_in()
        self.last_checked_in = checked_in
        # proactive: while a tram is checked in, select phase 1 whenever it is valid under the
        # enforcer mask (which already enforces min_green and the absolute max_green bound).
        if checked_in and mask[PHASE_TRAM] > 0.5:
            return PHASE_TRAM
        # otherwise (no check-in, or phase 1 blocked by max_green): plain MP argmax over allowed
        scores = self._compute_phase_pressures()
        masked = np.where(np.asarray(mask) > 0.5, scores, -np.inf)
        if np.all(np.isinf(masked)):
            return self._enforcer._last_green_phase or 0
        return int(np.argmax(masked))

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


# Phase → approach names served (using the same zone_pressure logic)
# Each phase gets credit for approaches that have ANY green in that phase.
PHASE_APPROACHES = {
    0: ["meltem_east", "meltem_west"],   # Meltem E+W through/right
    1: ["baha_north", "baha_south"],     # Tram priority phase (baha rights; tram is handled separately)
    2: ["baha_north", "baha_south"],     # Baha N+S through/left/right
}

# Tram approaches that are served in phase 1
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
    ):
        self.zone_m = zone_m
        self.n_phases = n_phases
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
        """
        Compute a pressure score for each phase.

        Score = sum of per-approach incoming zone vehicle counts for the phase's approaches.
        This is the "phase pressure" from Max-Pressure: sum of incoming vehicles that
        WOULD benefit from a green, minus outgoing. In the zone-based formulation, we
        compute per-approach: incoming_zone_count - outgoing_zone_count for each phase.
        """
        scores = np.zeros(self.n_phases, dtype=np.float32)

        try:
            # Get all approach incoming counts once
            incoming = {}
            outgoing = {}
            for ap_name, ap in APPROACHES.items():
                n_in = 0
                zone_start = max(0.0, ap.length_m - self.zone_m)
                for lane_id in ap.lanes:
                    for v in traci.lane.getLastStepVehicleIDs(lane_id):
                        if traci.vehicle.getLanePosition(v) >= zone_start:
                            n_in += 1
                if ap.length_m < self.zone_m:
                    for up_edge, min_pos in ap.zone_upstream.items():
                        for lane_idx in range(traci.edge.getLaneNumber(up_edge)):
                            lid = f"{up_edge}_{lane_idx}"
                            for v in traci.lane.getLastStepVehicleIDs(lid):
                                if traci.vehicle.getLanePosition(v) < min_pos:
                                    continue
                                try:
                                    route = traci.vehicle.getRoute(v)
                                    if ap.edge in route:
                                        ei = route.index(up_edge) if up_edge in route else -1
                                        ai = route.index(ap.edge)
                                        if ei < ai:
                                            n_in += 1
                                except Exception:
                                    pass
                incoming[ap_name] = n_in

            # Outgoing: vehicles within zone_m of junction exit on departure lanes
            dep_lanes = self._zone_feats._departure_lanes if self._zone_feats else []
            total_out = 0
            for lane_id in dep_lanes:
                try:
                    for v in traci.lane.getLastStepVehicleIDs(lane_id):
                        if traci.vehicle.getLanePosition(v) <= self.zone_m:
                            total_out += 1
                except Exception:
                    pass

            # Tram incoming
            tram_in = {}
            for tram_name, ta in TRAM_APPROACHES.items():
                lane_id = ta["lane"]
                try:
                    lane_len = traci.lane.getLength(lane_id)
                except Exception:
                    lane_len = ta["length_m"]
                zone_start = max(0.0, lane_len - self.zone_m)
                n_tram = 0
                for v in traci.lane.getLastStepVehicleIDs(lane_id):
                    if traci.vehicle.getLanePosition(v) >= zone_start:
                        n_tram += 1
                tram_in[tram_name] = n_tram

            # Phase scores: sum incoming of served approaches - outgoing (shared)
            # Outgoing is shared so we subtract it from every phase equally;
            # simplification: use just incoming sum (relative ranking is unchanged)
            for phase_idx, ap_names in PHASE_APPROACHES.items():
                score = sum(incoming.get(n, 0) for n in ap_names)
                # Add tram incoming for phases that serve trams
                for tram_name in PHASE_TRAM_APPROACHES.get(phase_idx, []):
                    score += tram_in.get(tram_name, 0)
                scores[phase_idx] = float(score)

        except Exception:
            pass

        return scores

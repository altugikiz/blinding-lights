"""
tls_env.py — extended SumoEnvironment wrapper implementing F3/H config flags.

Observation v2 (obs_zone_m > 0):
  [0-2]  phase one-hot
  [3]    min_green_flag (1 = switch allowed)
  [4]    time_in_phase_norm = elapsed / max_green, clipped at 1.0
  [5-11] 7 car-lane densities (baha_north, me_L0, me_L1, me_L2, baha_south, mw_L0, mw_L1)
  [12-18] 7 car-lane queues (same order)
  [19-20] baha_north upstream density, queue
  [21-22] baha_south upstream density, queue
  [23]   tram T3:0 nearest dist to stop line / 600 m (1.0 = none)
  [24]   tram T3:0 stopped at stop line (0/1)
  [25]   tram T3:0 dwelling at Meltem stop (0/1)
  [26]   tram T3:1 nearest dist to stop line / 600 m
  [27]   tram T3:1 stopped at stop line (0/1)
  Total: 28 features

Reward (reward_zone_m > 0):
  zone_pressure = Σ(veh in 200 m downstream) − Σ(veh in 200 m upstream)
  zone_m = 0: exact sumo-rl pressure (getLastStepVehicleNumber, out_lanes − lanes, no abs).

Action masking (enforce_max_green=True):
  min_green not reached → only current phase valid
  time_in_phase_norm >= 1 → current phase invalid
  TLSEnv.action_masks() returns float32 array of shape (n_actions,).

Defaults reproduce dqn_shared.py behaviour (obs_zone_m=0, reward_zone_m=0,
enforce_max_green=False, reward_fn="pressure") for reproducibility of old results.
"""

from __future__ import annotations

import os, sys, random, subprocess, tempfile, types
from pathlib import Path
from typing import Optional

import gymnasium as gym
import numpy as np
import traci

from env_config import EnvConfig
from approach_defs import (
    TARGET_TLS, APPROACHES, TRAM_APPROACHES,
    GREEN_PHASE_STATES, YELLOW_STATES,
)

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from sumo_rl import SumoEnvironment

REPO_ROOT = Path(__file__).parent.parent

# Per-lane constants for v2 obs
CAR_LANE_ORDER = [
    "336112873#4_0",   # baha_north
    "91763916#5_0",    # meltem_east L0
    "91763916#5_1",    # meltem_east L1
    "91763916#5_2",    # meltem_east L2
    "91763930#2_0",    # baha_south
    "963338738#0_0",   # meltem_west L0
    "963338738#0_1",   # meltem_west L1
]

# Departure (outgoing) lanes of TARGET_TLS used by the reward's N_out term, in
# getControlledLinks dedup order (= ZoneFeatureComputer._departure_lanes). Includes
# the two tram exit lanes (963340892#14_0, 963340891#6_0). Used ONLY by the stage-4
# outgoing-lane observation (cfg.obs_outgoing). Provenance: getControlledLinks on
# sumo/v2s/osm.net.xml.gz, queried 2026-10-10 (asserted == _departure_lanes at runtime).
DEPARTURE_LANES = [
    "91763916#7_0",     # meltem exit L0
    "336112873#8_0",    # baha_north/U exit
    "963338738#3_1",    # meltem_west exit L1
    "91763930#6_0",     # baha_south/right exit
    "91763916#7_1",     # meltem exit L1
    "91763916#7_2",     # meltem exit L2
    "963340892#14_0",   # tram T3:0 exit
    "963338738#3_0",    # meltem_west exit L0
    "963340891#6_0",    # tram T3:1 exit
]

TRAM_DIST_NORM = 600.0   # normalisation distance for tram-to-stop-line distance

OBS_V2_SIZE = 28
OBS_V2_LABELS = (
    "phase_0_hot", "phase_1_hot", "phase_2_hot",
    "min_green_flag", "time_in_phase_norm",
    "baha_north_density",
    "meltem_east_L0_density", "meltem_east_L1_density", "meltem_east_L2_density",
    "baha_south_density",
    "meltem_west_L0_density", "meltem_west_L1_density",
    "baha_north_queue",
    "meltem_east_L0_queue", "meltem_east_L1_queue", "meltem_east_L2_queue",
    "baha_south_queue",
    "meltem_west_L0_queue", "meltem_west_L1_queue",
    "baha_north_upstream_density", "baha_north_upstream_queue",
    "baha_south_upstream_density", "baha_south_upstream_queue",
    "tram_t30_dist_norm", "tram_t30_stopped_at_line", "tram_t30_at_meltem_stop",
    "tram_t31_dist_norm", "tram_t31_stopped_at_line",
)
assert len(OBS_V2_LABELS) == OBS_V2_SIZE


# ─── Zone feature computation ──────────────────────────────────────────────────

class ZoneFeatureComputer:
    """
    Computes per-lane obs features and zone-based pressure reward.

    zone_pressure(zone_m=0) exactly reproduces sumo-rl get_pressure():
      sum(getLastStepVehicleNumber for out_lanes) − sum(getLastStepVehicleNumber for lanes)
    zone_pressure(zone_m=200) extends to 200 m upstream (incoming) and 200 m downstream
    (outgoing) of the stop line / junction exit.

    compute_v2_obs() builds the 28-feature observation vector.
    """

    MIN_GAP = 2.5   # sumo-rl default vehicle minimum gap (m)

    def __init__(self, sumo_client):
        self._sumo = sumo_client
        self._departure_lanes: list[str] = []
        self._meltem_stop_range: Optional[tuple[float, float]] = None

    def initialize(self):
        """Call once after traci is running (i.e. after env.reset())."""
        self._departure_lanes = self._find_departure_lanes()
        self._meltem_stop_range = self._find_meltem_stop()

    # ── departure lane discovery ───────────────────────────────────────────────

    def _find_departure_lanes(self) -> list[str]:
        """
        sumo-rl: out_lanes = [link[0][1] for link in getControlledLinks(id)]
        Replicate that exactly so zone_pressure(0) matches sumo-rl's get_pressure().
        """
        try:
            raw = self._sumo.trafficlight.getControlledLinks(TARGET_TLS)
            seen: set[str] = set()
            result = []
            for group in raw:
                if group:
                    out = group[0][1]
                    if out and out not in seen:
                        seen.add(out)
                        result.append(out)
            return result
        except Exception:
            return []

    def _find_meltem_stop(self) -> Optional[tuple[float, float]]:
        """Locate the Meltem tram stop on edge 963340892#11 (T3:0 approach)."""
        try:
            t30_lane = TRAM_APPROACHES["tram_t3_0"]["lane"]
            t30_len = self._sumo.lane.getLength(t30_lane)
            for sid in self._sumo.busstop.getIDList():
                lane = self._sumo.busstop.getLaneID(sid)
                if "963340892#11" in lane:
                    s = self._sumo.busstop.getStartPos(sid)
                    e = self._sumo.busstop.getEndPos(sid)
                    # Exclude the final stop (at the junction stop bar)
                    if e < t30_len - 5.0:
                        return (s, e)
        except Exception:
            pass
        return None

    # ── pressure reward ─────────────────────────────────────────────────────────

    def zone_pressure(self, zone_m: float = 0.0) -> float:
        """
        zone_m = 0: exact sumo-rl pressure (vehicle count, out − in, no abs).
        zone_m > 0: vehicles within zone_m upstream (incoming) and zone_m downstream
                    (outgoing) of the junction.
        """
        if zone_m <= 0:
            # Exact match: use same lane lists as sumo-rl
            lanes = list(dict.fromkeys(
                self._sumo.trafficlight.getControlledLanes(TARGET_TLS)
            ))
            total_in = sum(
                self._sumo.lane.getLastStepVehicleNumber(l) for l in lanes
            )
            total_out = sum(
                self._sumo.lane.getLastStepVehicleNumber(l)
                for l in self._departure_lanes
            )
        else:
            total_in = float(self._incoming_zone_count(zone_m))
            total_out = float(self._outgoing_zone_count(zone_m))

        return float(total_out - total_in)

    def _incoming_zone_count(self, zone_m: float) -> int:
        """Vehicle count within zone_m m upstream of each approach stop line."""
        total = 0
        # Car approaches
        for ap in APPROACHES.values():
            zone_start = max(0.0, ap.length_m - zone_m)
            for lane_id in ap.lanes:
                for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                    if self._sumo.vehicle.getLanePosition(v) >= zone_start:
                        total += 1
            # Upstream edges (only when approach is shorter than zone)
            if ap.length_m < zone_m:
                for up_edge, min_pos in ap.zone_upstream.items():
                    for lane_idx in range(self._sumo.edge.getLaneNumber(up_edge)):
                        lane_id = f"{up_edge}_{lane_idx}"
                        for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                            if self._sumo.vehicle.getLanePosition(v) < min_pos:
                                continue
                            try:
                                route = self._sumo.vehicle.getRoute(v)
                                if ap.edge in route:
                                    ei = route.index(up_edge) if up_edge in route else -1
                                    ai = route.index(ap.edge)
                                    if ei < ai:
                                        total += 1
                            except Exception:
                                pass
        # Tram approach lanes (no upstream defined)
        for ta in TRAM_APPROACHES.values():
            lane_id = ta["lane"]
            lane_len = ta["length_m"]
            zone_start = max(0.0, lane_len - zone_m)
            for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                if self._sumo.vehicle.getLanePosition(v) >= zone_start:
                    total += 1
        return total

    def tram_zone_count(self, zone_m: float) -> int:
        """Number of trams within zone_m upstream of the two tram stop lines."""
        total = 0
        for ta in TRAM_APPROACHES.values():
            lane_id = ta["lane"]
            lane_len = ta["length_m"]
            zone_start = max(0.0, lane_len - zone_m)
            for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                if self._sumo.vehicle.getLanePosition(v) >= zone_start:
                    total += 1
        return total

    def tram_max_stopline_wait(self, wait_state: dict, delta_time: float,
                               near_m: float = 12.0) -> float:
        """Update per-tram stop-line wait and return the current max (seconds).

        wait_state: {vid: accumulated_wait_s} mutated in place. A tram counts as
        waiting when it is within near_m of its stop line and nearly stopped.
        """
        waiting_now = set()
        for ta in TRAM_APPROACHES.values():
            lane_id = ta["lane"]
            try:
                lane_len = self._sumo.lane.getLength(lane_id)
            except Exception:
                lane_len = ta["length_m"]
            for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                try:
                    pos = self._sumo.vehicle.getLanePosition(v)
                    spd = self._sumo.vehicle.getSpeed(v)
                except Exception:
                    continue
                if (lane_len - pos) <= near_m and spd < 0.1:
                    wait_state[v] = wait_state.get(v, 0.0) + delta_time
                    waiting_now.add(v)
        for vid in list(wait_state.keys()):
            if vid not in waiting_now:
                del wait_state[vid]
        return max(wait_state.values()) if wait_state else 0.0

    def _outgoing_zone_count(self, zone_m: float) -> int:
        """Vehicle count within zone_m m downstream of junction exit on departure lanes."""
        total = 0
        for lane_id in self._departure_lanes:
            try:
                for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                    if self._sumo.vehicle.getLanePosition(v) <= zone_m:
                        total += 1
            except Exception:
                pass
        return total

    # ── obs v2 ─────────────────────────────────────────────────────────────────

    def per_lane_density_queue(self, lane_id: str) -> tuple[float, float]:
        """(density, queue) normalised by lane capacity."""
        try:
            n = self._sumo.lane.getLastStepVehicleNumber(lane_id)
            h = self._sumo.lane.getLastStepHaltingNumber(lane_id)
            length = self._sumo.lane.getLength(lane_id)
            mean_len = self._sumo.lane.getLastStepLength(lane_id)
            if mean_len <= 0:
                mean_len = 5.0
            cap = max(1.0, length / (self.MIN_GAP + mean_len))
            return min(1.0, n / cap), min(1.0, h / cap)
        except Exception:
            return 0.0, 0.0

    def outgoing_density(self, lane_id: str, zone_m: float) -> float:
        """Stage-4 obs: vehicles within zone_m downstream of the junction on an outgoing
        lane, normalised by that 200 m segment's capacity — identical normalisation to
        per_lane_density_queue (cap = segment_len / (MIN_GAP + mean_veh_len), min 1.0).
        Counting mirrors _outgoing_zone_count (lane position <= zone_m)."""
        try:
            length = self._sumo.lane.getLength(lane_id)
            mean_len = self._sumo.lane.getLastStepLength(lane_id)
            if mean_len <= 0:
                mean_len = 5.0
            seg = min(length, zone_m)
            cap = max(1.0, seg / (self.MIN_GAP + mean_len))
            n = sum(1 for v in self._sumo.lane.getLastStepVehicleIDs(lane_id)
                    if self._sumo.vehicle.getLanePosition(v) <= zone_m)
            return min(1.0, n / cap)
        except Exception:
            return 0.0

    def upstream_density_queue(self, approach_name: str, zone_m: float) -> tuple[float, float]:
        """(density, queue) for the upstream-only portion of zone for a short approach."""
        ap = APPROACHES[approach_name]
        if ap.length_m >= zone_m:
            return 0.0, 0.0
        remaining = zone_m - ap.length_m
        cap = max(1.0, remaining / 7.5)  # 1 lane, ~7.5 m per vehicle
        total_n = 0
        total_h = 0
        for up_edge, min_pos in ap.zone_upstream.items():
            try:
                for lane_idx in range(self._sumo.edge.getLaneNumber(up_edge)):
                    lane_id = f"{up_edge}_{lane_idx}"
                    for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                        pos = self._sumo.vehicle.getLanePosition(v)
                        if pos < min_pos:
                            continue
                        try:
                            route = self._sumo.vehicle.getRoute(v)
                            if ap.edge in route:
                                ei = route.index(up_edge) if up_edge in route else -1
                                ai = route.index(ap.edge)
                                if ei < ai:
                                    total_n += 1
                                    if self._sumo.vehicle.getSpeed(v) < 0.1:
                                        total_h += 1
                        except Exception:
                            pass
            except Exception:
                pass
        return min(1.0, total_n / cap), min(1.0, total_h / cap)

    def tram_features_v2(self) -> list[float]:
        """
        5 features: [dist_t30, stopped_t30, at_meltem_t30, dist_t31, stopped_t31]
        dist: nearest tram distance to stop line / TRAM_DIST_NORM (1.0 = none)
        stopped_at_line: speed < 0.5 m/s AND within 5 m of lane end
        at_meltem_stop: tram present at Meltem stop position (T3:0 only)
        """
        feats = []

        # T3:0 (Müze→Varsak)
        t30_lane = TRAM_APPROACHES["tram_t3_0"]["lane"]
        t30_len = TRAM_APPROACHES["tram_t3_0"]["length_m"]
        try:
            t30_len = self._sumo.lane.getLength(t30_lane)
        except Exception:
            pass

        min_dist = TRAM_DIST_NORM
        stopped_line = 0.0
        at_meltem = 0.0
        try:
            for v in self._sumo.lane.getLastStepVehicleIDs(t30_lane):
                pos = self._sumo.vehicle.getLanePosition(v)
                dist = t30_len - pos
                if dist < min_dist:
                    min_dist = dist
                speed = self._sumo.vehicle.getSpeed(v)
                if dist <= 5.0 and speed < 0.5:
                    stopped_line = 1.0
                if self._meltem_stop_range is not None:
                    s, e = self._meltem_stop_range
                    if s <= pos <= e and speed < 0.5:
                        at_meltem = 1.0
        except Exception:
            pass
        feats.extend([min(1.0, min_dist / TRAM_DIST_NORM), stopped_line, at_meltem])

        # T3:1 (Varsak→Müze)
        t31_lane = TRAM_APPROACHES["tram_t3_1"]["lane"]
        t31_len = TRAM_APPROACHES["tram_t3_1"]["length_m"]
        try:
            t31_len = self._sumo.lane.getLength(t31_lane)
        except Exception:
            pass

        min_dist = TRAM_DIST_NORM
        stopped_line = 0.0
        try:
            for v in self._sumo.lane.getLastStepVehicleIDs(t31_lane):
                pos = self._sumo.vehicle.getLanePosition(v)
                dist = t31_len - pos
                if dist < min_dist:
                    min_dist = dist
                if dist <= 5.0 and self._sumo.vehicle.getSpeed(v) < 0.5:
                    stopped_line = 1.0
        except Exception:
            pass
        feats.extend([min(1.0, min_dist / TRAM_DIST_NORM), stopped_line])

        return feats  # 5 features

    def compute_v2_obs(
        self,
        phase_elapsed: float,
        max_green: int,
        min_green: int,
        current_green_phase: Optional[int],
        zone_m: float = 200.0,
    ) -> np.ndarray:
        """
        Build the 28-feature v2 observation vector.
        phase_elapsed: seconds the current green phase has been active
        """
        vec = []

        # [0-2] phase one-hot
        if current_green_phase is None:
            vec.extend([0.0, 0.0, 0.0])
        else:
            vec.extend([float(current_green_phase == i) for i in range(3)])

        # [3] min_green_flag
        vec.append(1.0 if phase_elapsed >= min_green else 0.0)

        # [4] time_in_phase_norm
        vec.append(min(1.0, phase_elapsed / max_green) if max_green > 0 else 0.0)

        # [5-11] car-lane densities
        for lane_id in CAR_LANE_ORDER:
            d, _ = self.per_lane_density_queue(lane_id)
            vec.append(d)

        # [12-18] car-lane queues
        for lane_id in CAR_LANE_ORDER:
            _, q = self.per_lane_density_queue(lane_id)
            vec.append(q)

        # [19-20] baha_north upstream density, queue
        d_up, q_up = self.upstream_density_queue("baha_north", zone_m)
        vec.extend([d_up, q_up])

        # [21-22] baha_south upstream density, queue
        d_up, q_up = self.upstream_density_queue("baha_south", zone_m)
        vec.extend([d_up, q_up])

        # [23-27] tram features
        vec.extend(self.tram_features_v2())

        return np.array(vec, dtype=np.float32)

    # ── legacy v1 (15 features, kept for backward compatibility) ────────────────

    def compute(self) -> dict[str, dict[str, float]]:
        """Legacy: zone density/queue per car approach (15-feature obs, v1)."""
        # Keep unchanged for backward compat; returns per-approach dict
        result = {}
        _ZONE_CAP = 200.0 / 7.5
        for name, ap in APPROACHES.items():
            cap = ap.n_lanes * _ZONE_CAP
            total_n = 0
            total_h = 0
            zone_start = max(0.0, ap.length_m - 200.0)
            for lane_id in ap.lanes:
                for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                    pos = self._sumo.vehicle.getLanePosition(v)
                    if pos >= zone_start:
                        total_n += 1
                        if self._sumo.vehicle.getSpeed(v) < 0.1:
                            total_h += 1
            for up_edge, min_pos in ap.zone_upstream.items():
                for lane_idx in range(self._sumo.edge.getLaneNumber(up_edge)):
                    lid = f"{up_edge}_{lane_idx}"
                    for v in self._sumo.lane.getLastStepVehicleIDs(lid):
                        pos = self._sumo.vehicle.getLanePosition(v)
                        if pos < min_pos:
                            continue
                        try:
                            route = self._sumo.vehicle.getRoute(v)
                            if ap.edge in route:
                                ei = route.index(up_edge) if up_edge in route else -1
                                ai = route.index(ap.edge)
                                if ei < ai:
                                    total_n += 1
                                    if self._sumo.vehicle.getSpeed(v) < 0.1:
                                        total_h += 1
                        except Exception:
                            pass
            result[name] = {
                "density": min(1.0, total_n / max(cap, 1)),
                "queue":   min(1.0, total_h / max(cap, 1)),
            }
        return result

    def tram_features(self) -> list[float]:
        """Legacy: [density_t30, queue_t30, density_t31, queue_t31]."""
        feats = []
        for key in ("tram_t3_0", "tram_t3_1"):
            ta = TRAM_APPROACHES[key]
            lane = ta["lane"]
            cap = ta["length_m"] / 7.5
            try:
                n = self._sumo.lane.getLastStepVehicleNumber(lane)
                h = self._sumo.lane.getLastStepHaltingNumber(lane)
            except Exception:
                n, h = 0, 0
            feats.extend([min(1.0, n / max(cap, 1)), min(1.0, h / max(cap, 1))])
        return feats


# ─── Max-green enforcer ────────────────────────────────────────────────────────

class MaxGreenEnforcer:
    """
    Tracks elapsed time in the current green phase.

    update(sumo_client): call AFTER each inner env step to advance the clock.
    get_mask(): returns float32 action mask (1=valid, 0=invalid).
    get_phase_elapsed(): seconds current green phase has been active.
    get_min_green_flag(): 1.0 if switch is allowed, 0.0 if min_green not reached.
    get_time_norm(): phase_elapsed / max_green, clipped at 1.0.

    When enforce=True, get_mask() enforces min_green and max_green constraints.
    When enforce=False, get_mask() always returns all-ones (obs tracking only).
    """

    def __init__(self, max_green: int, delta_time: int, min_green: int,
                 n_phases: int = 3, enforce: bool = True):
        self.max_green = max_green
        self.delta_time = delta_time
        self.min_green = min_green
        self.n_phases = n_phases
        self.enforce = enforce
        self._phase_elapsed: float = 0.0
        self._last_green_phase: Optional[int] = None

    def reset(self):
        self._phase_elapsed = 0.0
        self._last_green_phase = None

    def current_phase_index(self, sumo_client) -> Optional[int]:
        state = sumo_client.trafficlight.getRedYellowGreenState(TARGET_TLS)
        if state in YELLOW_STATES:
            return None
        for idx, s in GREEN_PHASE_STATES.items():
            if state == s:
                return idx
        return None

    def update(self, sumo_client):
        """Advance elapsed counter. Call once per decision step after inner.step()."""
        gp = self.current_phase_index(sumo_client)
        if gp is None:
            return  # yellow; don't advance green timer
        if gp != self._last_green_phase:
            self._phase_elapsed = float(self.delta_time)
            self._last_green_phase = gp
        else:
            self._phase_elapsed += self.delta_time

    def get_phase_elapsed(self) -> float:
        return self._phase_elapsed

    def get_min_green_flag(self) -> float:
        return 1.0 if self._phase_elapsed >= self.min_green else 0.0

    def get_time_norm(self) -> float:
        return min(1.0, self._phase_elapsed / self.max_green) if self.max_green > 0 else 0.0

    def get_mask(self) -> np.ndarray:
        """
        Returns float32 mask of shape (n_phases,):
          1.0 = action valid, 0.0 = action invalid.
        Only enforces if self.enforce=True.
        """
        mask = np.ones(self.n_phases, dtype=np.float32)
        if not self.enforce:
            return mask
        gp = self._last_green_phase
        if gp is None:
            return mask
        if self._phase_elapsed < self.min_green:
            mask[:] = 0.0
            mask[gp] = 1.0
        elif self._phase_elapsed >= self.max_green:
            mask[gp] = 0.0
        return mask

    # Legacy: used by smoke_test_f4 which checks enforce_max_green path
    def should_force_switch(self, sumo_client) -> bool:
        """Deprecated: used only when enforce=True without masking (smoke test)."""
        gp = self.current_phase_index(sumo_client)
        if gp is None:
            return False
        if gp != self._last_green_phase:
            self._phase_elapsed = float(self.delta_time)
            self._last_green_phase = gp
        else:
            self._phase_elapsed += self.delta_time
        return self._phase_elapsed >= self.max_green


# ─── Environment wrapper ───────────────────────────────────────────────────────

class TLSEnv(gym.Env):
    """
    Wraps SumoEnvironment with zone obs (v2, 28 features), zone reward,
    max-green masking, and tram-route regeneration.

    When all flags are at defaults this wrapper is transparent: obs=22-dim legacy,
    reward = sumo-rl pressure, no masking.

    action_masks() returns a float32 array of shape (n_actions,) suitable for
    MaskedDQN or sb3-contrib.  All-ones when enforce_max_green=False.
    """

    metadata = {"render_modes": []}

    def __init__(
        self,
        net_file: str,
        route_file: str,
        cfg: EnvConfig,
        additional_sumo_args: list[str] | None = None,
        tram_route_file: str | None = None,
    ):
        super().__init__()
        self.cfg = cfg
        self._net_file = net_file
        self._base_route_file = route_file
        self._tram_route_file = tram_route_file
        self._additional_sumo_args = additional_sumo_args or []
        self._zone_feats: Optional[ZoneFeatureComputer] = None
        self._enforcer: Optional[MaxGreenEnforcer] = None
        self._inner: Optional[SumoEnvironment] = None
        self._episode_tram_file: Optional[str] = None
        self._build_inner()

    # ── inner env construction ────────────────────────────────────────────────

    def _build_inner(self, episode_tram_file: Optional[str] = None) -> None:
        route_files = [self._base_route_file]
        if episode_tram_file:
            route_files.append(episode_tram_file)
        elif self._tram_route_file:
            route_files.append(self._tram_route_file)

        inner = SumoEnvironment(
            net_file=self._net_file,
            route_file=",".join(route_files),
            use_gui=False,
            num_seconds=self.cfg.sim_seconds,
            delta_time=self.cfg.delta_time,
            yellow_time=self.cfg.yellow_time,
            min_green=self.cfg.min_green,
            single_agent=True,
            sumo_seed=self.cfg.sumo_seed,
            add_system_info=False,
            add_per_agent_info=False,
            reward_fn="pressure",   # A4: explicit; matches train_domain_random.py
        )
        inner.ts_ids = [TARGET_TLS]
        inner.observations = {TARGET_TLS: None}
        inner.rewards = {TARGET_TLS: None}
        if self._inner is not None:
            try:
                self._inner.close()
            except Exception:
                pass
        self._inner = inner
        self.observation_space = self._make_obs_space()
        self.action_space = inner.action_space

    def _make_obs_space(self):
        if self.cfg.obs_zone_m > 0:
            size = OBS_V2_SIZE + (1 if self.cfg.tram_service_mask else 0)
            if self.cfg.obs_outgoing:
                size += len(DEPARTURE_LANES)
            return gym.spaces.Box(
                low=0.0, high=1.0, shape=(size,), dtype=np.float32
            )
        return self._inner.observation_space

    # ── gym.Env interface ─────────────────────────────────────────────────────

    def reset(self, seed=None, options=None):
        if self.cfg.use_trams:
            self._episode_tram_file = self._generate_tram_routes()
            self._build_inner(episode_tram_file=self._episode_tram_file)

        obs, info = self._inner.reset(seed=seed, options=options)

        # All-red clearance (PROTOCOL_ALLRED): reapply the exact evaluation patch after each
        # inner reset (sumo-rl rebuilds the TrafficSignal per reset). Default 0 → no-op.
        if getattr(self.cfg, "all_red_s", 0):
            from evaluation import _install_all_red  # lazy: evaluation imports tls_env
            _install_all_red(self._inner, self.cfg.all_red_s,
                             getattr(self.cfg, "decision_mode", "legacy"))

        # Create / reset enforcer (always when obs_zone_m > 0 for timing features)
        need_enforcer = self.cfg.enforce_max_green or self.cfg.obs_zone_m > 0
        if need_enforcer:
            if self._enforcer is None:
                self._enforcer = MaxGreenEnforcer(
                    self.cfg.max_green,
                    self.cfg.delta_time,
                    self.cfg.min_green,
                    enforce=self.cfg.enforce_max_green,
                )
            self._enforcer.reset()

        # Stage-1 tram-wait state (V2) reset each episode
        self._tram_wait_state = {}
        self._tram_max_wait_s = 0.0

        if self.cfg.obs_zone_m > 0:
            self._zone_feats = ZoneFeatureComputer(traci)
            self._zone_feats.initialize()
            obs = self._zone_obs_v2()

        return obs, info

    def step(self, action):
        # C1: removed silent cyclic override.
        # Callers should use action_masks() before calling step().
        obs, reward, terminated, truncated, info = self._inner.step(action)

        # Update enforcer clock AFTER the inner step (new phase state is now visible)
        if self._enforcer is not None:
            self._enforcer.update(traci)

        # Update tram stop-line wait (V2 mask + obs feature)
        if self.cfg.tram_service_mask and self._zone_feats is not None:
            self._tram_max_wait_s = self._zone_feats.tram_max_stopline_wait(
                self._tram_wait_state, self.cfg.delta_time)

        if self.cfg.obs_zone_m > 0 and self._zone_feats is not None:
            obs = self._zone_obs_v2()

        if self.cfg.reward_zone_m > 0 and self._zone_feats is not None:
            reward = self._zone_feats.zone_pressure(self.cfg.reward_zone_m)
            # V3/Study D: weight each incoming tram as `w` vehicles in the pressure.
            # w = tram_weight when set (Study D), else tram_reward_weight (back-compat).
            w = self.cfg.tram_weight if self.cfg.tram_weight != 1.0 else self.cfg.tram_reward_weight
            if w != 1.0:
                n_tram = self._zone_feats.tram_zone_count(self.cfg.reward_zone_m)
                reward -= (w - 1.0) * n_tram

        if self.cfg.reward_scale and self.cfg.reward_scale != 1.0:
            reward = reward / self.cfg.reward_scale

        return obs, reward, terminated, truncated, info

    def _zone_obs_v2(self) -> np.ndarray:
        """Build the 28-feature v2 observation."""
        try:
            elapsed = self._enforcer.get_phase_elapsed() if self._enforcer else 0.0
            gp = (self._enforcer._last_green_phase
                  if self._enforcer and self._enforcer._last_green_phase is not None
                  else None)
            # If gp is still None (first step), query directly
            if gp is None:
                gp = self._enforcer.current_phase_index(traci) if self._enforcer else None

            obs = self._zone_feats.compute_v2_obs(
                phase_elapsed=elapsed,
                max_green=self.cfg.max_green,
                min_green=self.cfg.min_green,
                current_green_phase=gp,
                zone_m=self.cfg.obs_zone_m,
            )
            if self.cfg.tram_service_mask:
                w = min(1.0, self._tram_max_wait_s / max(1e-6, self.cfg.tram_t_max))
                obs = np.concatenate([obs, np.array([w], dtype=np.float32)])
            if self.cfg.obs_outgoing:
                # append AFTER index 28 (masks read obs[3],obs[4],obs[28] only)
                og = np.array([self._zone_feats.outgoing_density(l, self.cfg.obs_zone_m)
                               for l in DEPARTURE_LANES], dtype=np.float32)
                obs = np.concatenate([obs, og])
            return obs
        except Exception:
            size = OBS_V2_SIZE + (1 if self.cfg.tram_service_mask else 0)
            if self.cfg.obs_outgoing:
                size += len(DEPARTURE_LANES)
            return np.zeros(size, dtype=np.float32)

    # ── action masking ─────────────────────────────────────────────────────────

    def action_masks(self) -> np.ndarray:
        """
        Returns float32 mask of shape (n_actions,).
        1.0 = valid, 0.0 = invalid.
        All-ones when enforce_max_green=False.
        """
        base = (self._enforcer.get_mask() if self._enforcer is not None
                else np.ones(3, dtype=np.float32))
        if self.cfg.tram_service_mask:
            from tram_mask import tram_service_mask
            # a switch is allowed when the base mask is not locked to a single phase
            switch_allowed = float(np.asarray(base).sum()) > 1.0
            base = tram_service_mask(base, self._tram_max_wait_s,
                                     self.cfg.tram_t_max, switch_allowed)
        return base

    # ── render / close ─────────────────────────────────────────────────────────

    def render(self):
        return self._inner.render()

    def close(self):
        if self._inner is not None:
            self._inner.close()

    # ── tram route generation ─────────────────────────────────────────────────

    def _generate_tram_routes(self) -> str:
        from datetime import datetime, timedelta
        fmt = "%H:%M"
        window_start_dt = datetime.strptime(self.cfg.tram_window_start, fmt)
        window_end_dt   = datetime.strptime(self.cfg.tram_window_end,   fmt)
        window_secs = int((window_end_dt - window_start_dt).total_seconds())
        episode_secs = int(self.cfg.tram_window_h * 3600)
        latest_start_secs = window_secs - episode_secs
        if latest_start_secs < 0:
            raise ValueError(
                f"tram window [{self.cfg.tram_window_start}, {self.cfg.tram_window_end}] "
                f"too narrow for {self.cfg.tram_window_h} h episode"
            )
        offset_secs = random.randint(0, latest_start_secs)
        episode_start = window_start_dt + timedelta(seconds=offset_secs)
        sim_start_str = episode_start.strftime(fmt)

        out_file = Path(tempfile.mktemp(suffix="_tram.rou.xml"))
        make_routes = Path(__file__).parent / "make_tram_routes.py"
        cmd = [
            sys.executable, str(make_routes),
            "--sim-start", sim_start_str,
            "--sim-end", (episode_start + timedelta(hours=self.cfg.tram_window_h)).strftime(fmt),
            "--out-file", str(out_file),
        ]
        if self.cfg.provisional_tram_length:
            cmd.append("--provisional")
            self.cfg.stamp("PROVISIONAL: tram_length_m=null")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError(
                f"make_tram_routes.py failed (sim-start={sim_start_str}):\n"
                f"{result.stderr}"
            )
        return str(out_file)


# ─── Convenience factory ───────────────────────────────────────────────────────

def make_tls_env(
    net_file: str,
    route_file: str,
    cfg: EnvConfig | None = None,
    additional_sumo_args: list[str] | None = None,
    tram_route_file: str | None = None,
) -> TLSEnv:
    if cfg is None:
        cfg = EnvConfig()
    return TLSEnv(
        net_file=net_file,
        route_file=route_file,
        cfg=cfg,
        additional_sumo_args=additional_sumo_args,
        tram_route_file=tram_route_file,
    )

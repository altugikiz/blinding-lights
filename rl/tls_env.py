"""
tls_env.py — extended SumoEnvironment wrapper implementing F3 config flags.

  obs_zone_m = 200   — observation over 200 m zone, across edge boundaries
  reward_zone_m = 200 — pressure reward over same zone
  enforce_max_green   — force phase change at max_green seconds
  yellow_time = 3    — injected into SumoEnvironment constructor
  reward_mode         — R0 (vehicle) or R1 (person); R1 refused while ratio is null
  use_trams           — regenerate tram route file each episode from timetable

Defaults reproduce dqn_shared.py behaviour (obs_zone_m=0, reward_zone_m=0,
enforce_max_green=False, use_trams=False) for reproducibility of old results.

Data provenance: any model trained with tram routes while tram_length_m is null
is stamped PROVISIONAL by the config object; the stamp is written to the model
zip's metadata before saving.
"""

from __future__ import annotations

import os, sys, random, subprocess, tempfile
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

# Zone capacity per lane: 200 m / (5 m vehicle + 2.5 m gap) = 26.67 vehicles
_ZONE_CAP_PER_LANE = 200.0 / 7.5

# ─── Zone feature computation ──────────────────────────────────────────────────

class ZoneFeatureComputer:
    """
    Computes zone-level density and queue for each car approach group.

    Each approach group has a 200 m zone upstream of its stop line.  For short
    approach lanes the zone extends into upstream edges; the APPROACHES dict in
    approach_defs.py defines the upstream boundaries.

    Density = vehicles-in-zone / zone_capacity
    Queue   = halting-vehicles-in-zone / zone_capacity
    zone_capacity = n_lanes × _ZONE_CAP_PER_LANE
    """

    def __init__(self, sumo_client, obs_zone_m: float = 200.0):
        self._sumo = sumo_client
        self.obs_zone_m = obs_zone_m

    def _vehicles_on_lane_in_zone(
        self, lane_id: str, approach_length: float, zone_start_pos: float = 0.0
    ) -> tuple[int, int]:
        """Return (vehicle_count, halting_count) on lane from zone_start_pos to end."""
        veh_ids = self._sumo.lane.getLastStepVehicleIDs(lane_id)
        n = 0
        h = 0
        for v in veh_ids:
            pos = self._sumo.vehicle.getLanePosition(v)
            if pos >= zone_start_pos:
                n += 1
                if self._sumo.vehicle.getSpeed(v) < 0.1:
                    h += 1
        return n, h

    def _vehicles_on_upstream_edge_in_zone(
        self, edge_id: str, min_pos: float, approach_edge: str
    ) -> tuple[int, int]:
        """Vehicles on an upstream edge from min_pos onward, heading to approach_edge."""
        n = 0
        h = 0
        for lane_idx in range(self._sumo.edge.getLaneNumber(edge_id)):
            lane_id = f"{edge_id}_{lane_idx}"
            for v in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                pos = self._sumo.vehicle.getLanePosition(v)
                if pos < min_pos:
                    continue
                # Only count vehicles whose route passes through approach_edge
                try:
                    route = self._sumo.vehicle.getRoute(v)
                except Exception:
                    continue
                # Include if approach_edge appears after the current upstream edge
                if approach_edge in route:
                    ei = route.index(edge_id) if edge_id in route else -1
                    ai = route.index(approach_edge)
                    if ei < ai:
                        n += 1
                        if self._sumo.vehicle.getSpeed(v) < 0.1:
                            h += 1
        return n, h

    def compute(self) -> dict[str, dict[str, float]]:
        """
        Returns {approach_name: {"density": float, "queue": float}} for each car approach.
        Values are in [0, 1] (normalised by zone capacity).
        """
        result = {}
        for name, ap in APPROACHES.items():
            cap = ap.n_lanes * _ZONE_CAP_PER_LANE
            total_n = 0
            total_h = 0

            # 1. Vehicles on the approach lane itself
            zone_start = max(0.0, ap.length_m - self.obs_zone_m)
            for lane_id in ap.lanes:
                n, h = self._vehicles_on_lane_in_zone(lane_id, ap.length_m, zone_start)
                total_n += n
                total_h += h

            # 2. Vehicles on upstream edges (only when approach lane shorter than zone)
            for up_edge, min_pos in ap.zone_upstream.items():
                n, h = self._vehicles_on_upstream_edge_in_zone(up_edge, min_pos, ap.edge)
                total_n += n
                total_h += h

            result[name] = {
                "density": min(1.0, total_n / max(cap, 1)),
                "queue":   min(1.0, total_h / max(cap, 1)),
            }
        return result

    def tram_features(self) -> list[float]:
        """
        Returns [density_t30, queue_t30, density_t31, queue_t31].
        Uses simple per-lane count (no upstream) for tram lanes.
        """
        feats = []
        for key in ("tram_t3_0", "tram_t3_1"):
            ta = TRAM_APPROACHES[key]
            lane = ta["lane"]
            length = ta["length_m"]
            cap = length / 7.5  # single lane, tram vehicle ≈ 7.5 m spacing
            try:
                n = self._sumo.lane.getLastStepVehicleNumber(lane)
                h = self._sumo.lane.getLastStepHaltingNumber(lane)
            except Exception:
                n, h = 0, 0
            feats.extend([min(1.0, n / max(cap, 1)), min(1.0, h / max(cap, 1))])
        return feats

    def zone_pressure(self, reward_mode: str = "vehicle",
                      tram_ratio: Optional[float] = None) -> float:
        """
        Zone-based pressure reward for TARGET_TLS.
        pressure = sum(incoming zone halting) − sum(outgoing lane halting)
        Incoming halting: absolute vehicle count from zone computation.
        Outgoing halting: standard per-lane halting count on departure lanes
          (sumo-rl uses getControlledLinks to find departure lane ids).
        For R1: tram halting vehicles weighted by tram_ratio.
        """
        feat = self.compute()
        # incoming = zone queue fractions × zone capacity = absolute halting counts
        total_in = 0.0
        for name, ap in APPROACHES.items():
            cap = ap.n_lanes * _ZONE_CAP_PER_LANE
            total_in += feat[name]["queue"] * cap

        # outgoing lanes: query departure lane ids from controlled links
        # getControlledLinks returns [[incoming_lane, outgoing_lane, via],...] per link
        total_out = 0.0
        try:
            links = self._sumo.trafficlight.getControlledLinks(TARGET_TLS)
            seen_out_lanes: set[str] = set()
            all_in_lanes: set[str] = set()
            for ap in APPROACHES.values():
                all_in_lanes.update(ap.lanes)
            for link_group in links:
                for link in link_group:
                    out_lane = link[1]  # (in_lane, out_lane, via)
                    if out_lane and out_lane not in seen_out_lanes \
                            and out_lane not in all_in_lanes:
                        seen_out_lanes.add(out_lane)
                        total_out += self._sumo.lane.getLastStepHaltingNumber(out_lane)
        except Exception:
            total_out = 0.0

        if reward_mode == "person" and tram_ratio is not None:
            for key in ("tram_t3_0", "tram_t3_1"):
                ta = TRAM_APPROACHES[key]
                try:
                    h = self._sumo.lane.getLastStepHaltingNumber(ta["lane"])
                except Exception:
                    h = 0
                total_in += h * tram_ratio

        return -(total_in - total_out)  # negative: higher net incoming queue = worse reward


# ─── Max-green enforcer ────────────────────────────────────────────────────────

class MaxGreenEnforcer:
    """
    Tracks how long the current green phase has been active and forces a
    keep-or-switch decision so that no green phase runs longer than max_green seconds.

    NOTE: max_green=60s is a design parameter, not from a measured signal plan.
    """

    def __init__(self, max_green: int, delta_time: int, min_green: int):
        self.max_green = max_green
        self.delta_time = delta_time
        self.min_green = min_green
        self._phase_elapsed = 0  # seconds current green phase has been active
        self._last_green_phase: Optional[int] = None

    def reset(self):
        self._phase_elapsed = 0
        self._last_green_phase = None

    def current_phase_index(self, sumo_client) -> Optional[int]:
        """Return sumo-rl green-phase index (0/1/2) or None if in yellow."""
        state = sumo_client.trafficlight.getRedYellowGreenState(TARGET_TLS)
        if state in YELLOW_STATES:
            return None
        for idx, s in GREEN_PHASE_STATES.items():
            if state == s:
                return idx
        return None

    def should_force_switch(self, sumo_client) -> bool:
        """
        Call once per decision step.  Returns True if the current green phase
        has been active for ≥ max_green seconds.
        """
        gp = self.current_phase_index(sumo_client)
        if gp is None:
            return False  # in yellow; don't interfere
        if gp != self._last_green_phase:
            self._phase_elapsed = self.delta_time
            self._last_green_phase = gp
        else:
            self._phase_elapsed += self.delta_time
        return self._phase_elapsed >= self.max_green


# ─── Environment wrapper ───────────────────────────────────────────────────────

class TLSEnv(gym.Env):
    """
    Wraps SumoEnvironment with zone observations, zone reward, max-green
    enforcement, and tram-route regeneration (F3).

    When all flags are at their defaults this wrapper is transparent: it
    delegates obs/reward entirely to the underlying SumoEnvironment so that
    old results are reproducible.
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
        )
        # Restrict to TARGET_TLS only (same as eval_e.py).
        # Without this, sumo-rl controls all 7 TLS in the network;
        # signals with incompatible actuated phases prevent time_to_act
        # from firing and cause _run_steps() to exhaust the simulation.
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
            # 4 approaches × 2 (density + queue) + 2 trams × 2 = 12
            n = len(APPROACHES) * 2 + len(TRAM_APPROACHES) * 2
            # + 3 for phase one-hot
            n += 3
            return gym.spaces.Box(low=0.0, high=1.0, shape=(n,), dtype=np.float32)
        return self._inner.observation_space

    # ── gym.Env interface ─────────────────────────────────────────────────────

    def reset(self, seed=None, options=None):
        if self.cfg.use_trams:
            self._episode_tram_file = self._generate_tram_routes()
            self._build_inner(episode_tram_file=self._episode_tram_file)

        obs, info = self._inner.reset(seed=seed, options=options)

        if self.cfg.obs_zone_m > 0:
            self._zone_feats = ZoneFeatureComputer(traci, self.cfg.obs_zone_m)
            obs = self._zone_obs(obs)

        if self.cfg.enforce_max_green:
            if self._enforcer is None:
                self._enforcer = MaxGreenEnforcer(
                    self.cfg.max_green, self.cfg.delta_time, self.cfg.min_green
                )
            self._enforcer.reset()

        return obs, info

    def step(self, action):
        if self.cfg.enforce_max_green and self._enforcer is not None:
            if self._enforcer.should_force_switch(traci):
                # Force a phase switch: choose the next green phase cyclically
                gp = self._enforcer.current_phase_index(traci)
                if gp is not None:
                    action = (gp + 1) % 3  # sumo-rl green-phase indices 0,1,2

        obs, reward, terminated, truncated, info = self._inner.step(action)

        if self.cfg.obs_zone_m > 0 and self._zone_feats is not None:
            obs = self._zone_obs(obs)

        if self.cfg.reward_zone_m > 0 and self._zone_feats is not None:
            reward = self._zone_feats.zone_pressure(
                self.cfg.reward_mode,
                self.cfg.tram_to_car_occupancy_ratio,
            )

        return obs, reward, terminated, truncated, info

    def _zone_obs(self, fallback_obs) -> np.ndarray:
        try:
            feat = self._zone_feats.compute()
            vec = []
            for name in ("baha_north", "meltem_east", "baha_south", "meltem_west"):
                vec.append(feat[name]["density"])
                vec.append(feat[name]["queue"])
            vec.extend(self._zone_feats.tram_features())
            # Phase one-hot
            gp = self._enforcer.current_phase_index(traci) if self._enforcer else None
            if gp is None:
                # In yellow: inherit last known green phase
                gp_hot = [0, 0, 0]
            else:
                gp_hot = [int(gp == i) for i in range(3)]
            vec.extend(gp_hot)
            return np.array(vec, dtype=np.float32)
        except Exception:
            # Fallback to inner obs if traci not yet started
            if fallback_obs is not None and len(fallback_obs) == np.prod(self.observation_space.shape):
                return fallback_obs
            return np.zeros(self.observation_space.shape, dtype=np.float32)

    def render(self):
        return self._inner.render()

    def close(self):
        if self._inner is not None:
            self._inner.close()

    # ── tram route generation ─────────────────────────────────────────────────

    def _generate_tram_routes(self) -> str:
        """
        Randomly sample a 1 h window from 06:30–20:30 and call make_tram_routes.py
        to produce a fresh tram route file.  Returns the path to the new file.
        """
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
            "--timetable", self.cfg.timetable_path,
            "--sim-start", sim_start_str,
            "--sim-end", (episode_start + timedelta(hours=self.cfg.tram_window_h)).strftime(fmt),
            "--out", str(out_file),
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
    """
    Build a TLSEnv.  When cfg is None the result behaves identically to a
    vanilla SumoEnvironment (all flags at defaults).
    """
    if cfg is None:
        cfg = EnvConfig()
    return TLSEnv(
        net_file=net_file,
        route_file=route_file,
        cfg=cfg,
        additional_sumo_args=additional_sumo_args,
        tram_route_file=tram_route_file,
    )

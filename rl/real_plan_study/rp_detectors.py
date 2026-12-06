"""
rp_detectors.py — the ONE shared detector interface of the real-plan study (PREREGISTRATION §3).

Every controller reads the traffic state ONLY through a DetectorInterface instance; controllers
never receive a TraCI handle. What the interface exposes is limited to the pre-registered sensing:
  * cars: vehicles on the 7 car approach lanes and their 200 m upstream zones
          (same zone as the final configuration's RL observation / Max-Pressure);
  * trams: approach detection within TRAM_DETECT_M = 100 m of the stop line (both tram lanes);
  * the shared 60 s tram-wait counter (Amendment 1 b): advanced EVERY simulated second while a
    tram is within 12 m of its stop line and below 0.1 m/s, deleted when it leaves that state.

ParityGuard is a runtime assertion: while a controller decides, a profile hook flags any call
into the traci package whose call stack does not pass through this module.

Reused (read-only) existing code: tls_env.ZoneFeatureComputer (densities, queues, upstream zone,
zone pressure, tram zone count), pressure.lane_demands (headlink MP), pressure.movement_demands
(MP-full). No existing module is modified.
"""
from __future__ import annotations

import sys
from collections import defaultdict

import numpy as np
import traci

import rp_config as C
from approach_defs import APPROACHES
from tls_env import ZoneFeatureComputer, CAR_LANE_ORDER

DETECTOR_FILE = __file__
# phase -> approach name (approach_defs naming = approach location)
PHASE_APPROACH = {"P1": "meltem_west", "P2": "meltem_east", "P3": "baha_south", "P4": "baha_north"}


class DetectorInterface:
    def __init__(self, plan: dict, loop_distances=()):
        self.plan = plan
        self.zf = ZoneFeatureComputer(traci)
        self.zf.initialize()
        cl = traci.trafficlight.getControlledLinks(C.TLS)
        self.link_from = {i: l[0][0] for i, l in enumerate(cl)}
        # car approach lanes per phase (from-lanes of its green links, trams excluded)
        self.phase_lanes = {p: sorted({self.link_from[k] for k in plan["green"][p]
                                       if self.link_from[k] not in C.TRAM_LANES})
                            for p in C.PHASES}
        self.lane_len = {l: traci.lane.getLength(l) for l in CAR_LANE_ORDER + list(C.TRAM_LANES)}
        self.loop_distances = tuple(loop_distances)
        self._prev_pos = {l: {} for l in CAR_LANE_ORDER}
        self._last_cross = defaultdict(lambda: -1e9)      # (lane, d) -> last crossing time
        self.tram_wait = {}                                # vid -> accumulated seconds
        self._trams = []                                   # [(lane, vid, dist, speed)]
        self.t = 0.0

    # ── per-second update (called by the episode core, not by controllers) ────────
    def tick(self, t: float):
        self.t = t
        trams, waiting = [], set()
        for lane in C.TRAM_LANES:
            L = self.lane_len[lane]
            for v in traci.lane.getLastStepVehicleIDs(lane):
                d = L - traci.vehicle.getLanePosition(v)
                sp = traci.vehicle.getSpeed(v)
                trams.append((lane, v, d, sp))
                if d <= C.TRAM_NEAR_M and sp < C.TRAM_STOP_SPEED:
                    waiting.add(v)
        for v in waiting:
            self.tram_wait[v] = self.tram_wait.get(v, 0.0) + 1.0
        for v in list(self.tram_wait):
            if v not in waiting:
                del self.tram_wait[v]
        self._trams = trams
        if self.loop_distances:
            for lane in CAR_LANE_ORDER:
                L = self.lane_len[lane]
                prev = self._prev_pos[lane]
                cur = {v: traci.vehicle.getLanePosition(v)
                       for v in traci.lane.getLastStepVehicleIDs(lane)}
                for d in self.loop_distances:
                    det = max(0.0, L - d)          # clamped to lane start if lane shorter
                    for v, pos in cur.items():
                        p0 = prev.get(v)
                        if (p0 is None and pos >= det) or (p0 is not None and p0 < det <= pos):
                            self._last_cross[(lane, d)] = t
                self._prev_pos[lane] = cur

    # ── tram information (100 m approach detection) ───────────────────────────────
    def tram_detected(self) -> bool:
        return any(d <= C.TRAM_DETECT_M for _, _, d, _ in self._trams)

    def tram_max_wait(self) -> float:
        return max(self.tram_wait.values()) if self.tram_wait else 0.0

    # ── car information (200 m zone) ───────────────────────────────────────────────
    def zone_count(self, approach: str) -> int:
        """Vehicles in the approach's 200 m zone (approach lanes + upstream zone edges);
        identical counting to ZoneFeatureComputer._incoming_zone_count for one approach."""
        ap = APPROACHES[approach]
        zone_start = max(0.0, ap.length_m - C.ZONE_M)
        n = 0
        for lane in ap.lanes:
            for v in traci.lane.getLastStepVehicleIDs(lane):
                if traci.vehicle.getLanePosition(v) >= zone_start:
                    n += 1
        if ap.length_m < C.ZONE_M:
            for up, min_pos in ap.zone_upstream.items():
                for li in range(traci.edge.getLaneNumber(up)):
                    for v in traci.lane.getLastStepVehicleIDs(f"{up}_{li}"):
                        if traci.vehicle.getLanePosition(v) < min_pos:
                            continue
                        r = traci.vehicle.getRoute(v)
                        if ap.edge in r and (r.index(up) if up in r else -1) < r.index(ap.edge):
                            n += 1
        return n

    def phase_demand(self, phase: str) -> int:
        return self.zone_count(PHASE_APPROACH[phase]) if phase in PHASE_APPROACH else 0

    def seconds_since_crossing(self, phase: str, d: float) -> float:
        """Gap since the last vehicle crossed the virtual point detector at d m upstream of
        the stop line on any approach lane of the phase."""
        last = max((self._last_cross[(l, d)] for l in self.phase_lanes[phase]), default=-1e9)
        return self.t - last

    def mp_scores(self, mode: str) -> np.ndarray:
        """Max-Pressure phase scores over the 4 vehicle phases (PT scored 0; it is selected by
        the proactive tram rule). headlink: pressure.lane_demands head-link assignment
        (final configuration). full: PressLight Def 5.3 via pressure.movement_demands.
        approach: Amendment 2a descriptive variant (approach lane counts only)."""
        import pressure
        s = np.zeros(len(C.PHASES), dtype=np.float64)
        if mode == "headlink":
            for dmd in pressure.lane_demands(C.ZONE_M):
                hl = dmd["head_link"]
                if hl is None:
                    continue
                for i, p in enumerate(C.PHASES[:4]):
                    if hl in self.plan["green"][p]:
                        s[i] += dmd["count"]
        elif mode == "full":
            for dmd in pressure.movement_demands(C.ZONE_M, traci):
                for i, p in enumerate(C.PHASES[:4]):
                    if dmd["link"] in self.plan["green"][p]:
                        s[i] += dmd["q_in"] - dmd["q_out"]
        elif mode == "approach":
            # Amendment 2a (descriptive only): approach-level-only pressure = vehicles on the
            # phase's own car approach lanes within ZONE_M of the stop line, from lane positions
            # only (no movement / head link / route / upstream edges / outgoing counts).
            for i, p in enumerate(C.PHASES[:4]):
                for lane in self.phase_lanes[p]:
                    start = max(0.0, self.lane_len[lane] - C.ZONE_M)
                    s[i] += sum(1 for v in traci.lane.getLastStepVehicleIDs(lane)
                                if traci.vehicle.getLanePosition(v) >= start)
        else:
            raise ValueError(mode)
        return s

    # ── RL observation (31) and reward (§4a D3, reward as final configuration) ───────
    def rl_observation(self, cur: int, elapsed: float) -> np.ndarray:
        p = C.PHASES[cur]
        v = [float(cur == i) for i in range(5)]
        v.append(1.0 if elapsed >= C.MIN_GREEN[p] else 0.0)
        v.append(min(1.0, elapsed / C.MAX_GREEN[p]))
        dens, ques = [], []
        for lane in CAR_LANE_ORDER:
            d, q = self.zf.per_lane_density_queue(lane)
            dens.append(d); ques.append(q)
        v += dens + ques
        v += list(self.zf.upstream_density_queue("baha_north", C.ZONE_M))
        v += list(self.zf.upstream_density_queue("baha_south", C.ZONE_M))
        v += self._tram_features_clipped()
        v.append(min(1.0, self.tram_max_wait() / C.TRAM_FORCE_S))
        obs = np.array(v, dtype=np.float32)
        assert obs.shape == (C.OBS_DIM,)
        return obs

    def _tram_features_clipped(self) -> list:
        """tls_env.tram_features_v2 restricted to trams within 100 m (§4a D3): a tram beyond
        100 m reads as 'no tram' (dist 1.0, flags 0)."""
        meltem = self.zf._meltem_stop_range
        out = []
        for k, lane in enumerate(C.TRAM_LANES):
            min_d, stopped, at_m = C.TRAM_DIST_NORM, 0.0, 0.0
            for ln, vid, d, sp in self._trams:
                if ln != lane or d > C.TRAM_DETECT_M:
                    continue
                min_d = min(min_d, d)
                if d <= 5.0 and sp < 0.5:
                    stopped = 1.0
                if k == 0 and meltem is not None:
                    pos = self.lane_len[lane] - d
                    if meltem[0] <= pos <= meltem[1] and sp < 0.5:
                        at_m = 1.0
            out += [min(1.0, min_d / C.TRAM_DIST_NORM), stopped] + ([at_m] if k == 0 else [])
        return out

    def rl_reward_raw(self, w: float = C.TRAM_WEIGHT) -> float:
        """Final configuration reward: zone_pressure(200) (= out − in) − (w−1)·n_tram(200)."""
        r = self.zf.zone_pressure(C.ZONE_M)
        if w != 1.0:
            r -= (w - 1.0) * self.zf.tram_zone_count(C.ZONE_M)
        return float(r)


class ParityGuard:
    """Runtime assertion that a controller reads TraCI only through DetectorInterface."""

    def __init__(self):
        self.violations = []
        self.checked_calls = 0

    def _prof(self, frame, event, arg):
        if event != "call":
            return
        fn = frame.f_code.co_filename
        if "/traci/" not in fn:
            return
        back = frame.f_back
        if back is not None and "/traci/" in back.f_code.co_filename:
            return                       # inner traci call; the entry point was checked
        self.checked_calls += 1
        f = back
        while f is not None:
            if f.f_code.co_filename == DETECTOR_FILE:
                return
            f = f.f_back
        self.violations.append(f"{frame.f_code.co_name} from {back.f_code.co_filename}:{back.f_lineno}")

    def __enter__(self):
        sys.setprofile(self._prof)
        return self

    def __exit__(self, *a):
        sys.setprofile(None)
        return False

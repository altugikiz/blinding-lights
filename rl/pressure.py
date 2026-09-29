"""
pressure.py — movement-aware phase pressure, shared by Max-Pressure and the RL reward.

Two modes:
  "headlink"  (correct, default): each incoming lane's zone queue is assigned ONCE,
              to the phase(s) that can actually discharge the lane's HEAD vehicle.
              The head vehicle's TLS connection index comes from getNextTLS(); a
              phase gets the lane's queue only if that connection index is green
              (G/g) in the phase. This prevents a shared single lane (e.g.
              baha_north) whose head is a through/left vehicle from crediting the
              "Tram + right turns" phase with the whole lane.

  "shared"    (legacy, for diagnostics only): each phase is credited the WHOLE zone
              queue of every approach that has ANY green in that phase. This is the
              M2 bug — phase 1 gets full baha_north+baha_south credit and starves
              phase 2 (baha through/left) at high density.

Zone definition (200 m) and vehicle counting mirror the V1 zone reward.
"""
from __future__ import annotations

import numpy as np
import traci

from approach_defs import (TARGET_TLS, APPROACHES, TRAM_APPROACHES,
                           GREEN_PHASE_STATES)

N_PHASES = 3
_GREEN = ("G", "g")


def _head_link(vid) -> int | None:
    """TLS connection index the vehicle will use at TARGET_TLS (from getNextTLS)."""
    try:
        for tid, idx, dist, state in traci.vehicle.getNextTLS(vid):
            if tid == TARGET_TLS:
                return int(idx)
    except Exception:
        pass
    return None


def lane_demands(zone_m: float = 200.0) -> list[dict]:
    """Per incoming lane: zone queue count and head-vehicle connection index.

    Returns a list of dicts: {lane, approach, count, head_link, is_tram}.
    Includes car approach stop-line lanes, upstream edges for short approaches,
    and the two tram approach lanes.
    """
    out = []
    for name, ap in APPROACHES.items():
        zone_start = max(0.0, ap.length_m - zone_m)
        for lane_id in ap.lanes:
            vids = []
            for v in traci.lane.getLastStepVehicleIDs(lane_id):
                if traci.vehicle.getLanePosition(v) >= zone_start:
                    vids.append(v)
            if not vids:
                continue
            head = max(vids, key=lambda v: traci.vehicle.getLanePosition(v))
            out.append({"lane": lane_id, "approach": name, "count": len(vids),
                        "head_link": _head_link(head), "is_tram": False})
        # upstream edges for short approaches (zone extends beyond the approach lane)
        if ap.length_m < zone_m:
            for up_edge, min_pos in ap.zone_upstream.items():
                try:
                    nlanes = traci.edge.getLaneNumber(up_edge)
                except Exception:
                    continue
                for li in range(nlanes):
                    lid = f"{up_edge}_{li}"
                    vids = []
                    try:
                        cand = traci.lane.getLastStepVehicleIDs(lid)
                    except Exception:
                        continue
                    for v in cand:
                        if traci.vehicle.getLanePosition(v) < min_pos:
                            continue
                        try:
                            route = traci.vehicle.getRoute(v)
                        except Exception:
                            continue
                        if ap.edge not in route:
                            continue
                        if up_edge in route and route.index(up_edge) < route.index(ap.edge):
                            vids.append(v)
                    if not vids:
                        continue
                    head = max(vids, key=lambda v: traci.vehicle.getLanePosition(v))
                    out.append({"lane": lid, "approach": name, "count": len(vids),
                                "head_link": _head_link(head), "is_tram": False})
    for name, ta in TRAM_APPROACHES.items():
        lane_id = ta["lane"]
        try:
            lane_len = traci.lane.getLength(lane_id)
        except Exception:
            lane_len = ta["length_m"]
        zone_start = max(0.0, lane_len - zone_m)
        vids = [v for v in traci.lane.getLastStepVehicleIDs(lane_id)
                if traci.vehicle.getLanePosition(v) >= zone_start]
        if not vids:
            continue
        head = max(vids, key=lambda v: traci.vehicle.getLanePosition(v))
        out.append({"lane": lane_id, "approach": name, "count": len(vids),
                    "head_link": _head_link(head), "is_tram": True})
    return out


def compute_phase_pressure(zone_m: float = 200.0, mode: str = "headlink"):
    """Return (scores[N_PHASES], demands) for the given mode.

    headlink: assign each lane's queue to phases whose green serves the head link.
    shared:   legacy approach-level over-counting (diagnostic).
    """
    demands = lane_demands(zone_m)
    scores = np.zeros(N_PHASES, dtype=np.float32)

    if mode == "headlink":
        for d in demands:
            hl = d["head_link"]
            if hl is None:
                continue
            for p in range(N_PHASES):
                st = GREEN_PHASE_STATES[p]
                if hl < len(st) and st[hl] in _GREEN:
                    scores[p] += d["count"]
        return scores, demands

    # legacy "shared" mode
    from max_pressure import PHASE_APPROACHES, PHASE_TRAM_APPROACHES
    per_ap = {}
    for d in demands:
        per_ap[d["approach"]] = per_ap.get(d["approach"], 0) + d["count"]
    for p in range(N_PHASES):
        s = sum(per_ap.get(a, 0) for a in PHASE_APPROACHES[p])
        for t in PHASE_TRAM_APPROACHES.get(p, []):
            s += per_ap.get(t, 0)
        scores[p] = float(s)
    return scores, demands

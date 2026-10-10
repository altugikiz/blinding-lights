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


# ── Stage-5 movement-level pressure (PressLight Wei et al. KDD 2019) ──────────────
# Movement m = a controlled TLS link k (incoming lane l, outgoing lane l' from
# getControlledLinks). q_in,m = vehicles within ZONE_M upstream of the stop line on l
# whose next TLS link == m (route/getNextTLS split, so SHARED lanes are split exactly,
# not by head vehicle). q_out,m = vehicles within ZONE_M downstream on l'. Trams are
# included via their own lanes/links (10, 20), same as stages 3b/4.
#
# PressLight Def 3.4 / Eq (1): movement pressure w(l,m)=x(l)/xmax(l) − x(m)/xmax(m)
#   (density = count / capacity; "if all lanes have the same xmax, w is simply the
#   difference of counts").
# PressLight Eq (2): intersection pressure Pi = | Σ_(l,m) w(l,m) |  (ABSOLUTE VALUE OF
#   THE SUM — per Eq (2) and the Fig-2 example Case B = |−2+1| = 1, NOT the sum of
#   absolute values).  Eq (3): reward r = −Pi.
MIN_GAP = 2.5   # sumo-rl default vehicle minimum gap (m); matches tls_env.ZoneFeatureComputer


def _lane_zone_cap(sumo, lane_id: str, zone_m: float) -> float:
    try:
        length = sumo.lane.getLength(lane_id)
        mean_len = sumo.lane.getLastStepLength(lane_id)
        if mean_len <= 0:
            mean_len = 5.0
        seg = min(length, zone_m)
        return max(1.0, seg / (MIN_GAP + mean_len))
    except Exception:
        return 1.0


def movement_demands(zone_m: float = 200.0, sumo=None) -> list[dict]:
    """Per controlled link m: {link, in_lane, out_lane, q_in, q_out, cap_in, cap_out}.
    q_in split by each vehicle's next TLS link (exact on shared lanes)."""
    s = sumo if sumo is not None else traci
    links = s.trafficlight.getControlledLinks(TARGET_TLS)
    # link k -> (in_lane, out_lane)
    io = {}
    for k, grp in enumerate(links):
        if grp:
            io[k] = (grp[0][0], grp[0][1])
    # link k -> outgoing edge (for the route-based fallback)
    out_edge = {k: ol.rsplit("_", 1)[0] for k, (il, ol) in io.items()}
    lane_links = {}
    for k, (il, ol) in io.items():
        lane_links.setdefault(il, []).append(k)

    def _link_of(vid, lane):
        """Link k this vehicle takes at TARGET_TLS. getNextTLS first; if it does not
        report the target TLS (e.g. a vehicle right at the stop line), fall back to the
        vehicle's route (next edge -> the lane's link with that outgoing edge); else the
        lane's first candidate link, so the per-lane split is exact."""
        try:
            for tid, idx, dist, st in s.vehicle.getNextTLS(vid):
                if tid == TARGET_TLS and int(idx) in io:
                    return int(idx)
        except Exception:
            pass
        cand = lane_links.get(lane, [])
        try:
            route = s.vehicle.getRoute(vid); cur = s.vehicle.getRoadID(vid)
            if cur in route:
                i = route.index(cur)
                if i + 1 < len(route):
                    ne = route[i + 1]
                    for k in cand:
                        if out_edge[k] == ne:
                            return k
        except Exception:
            pass
        return cand[0] if cand else None

    # q_in: for each unique incoming lane, split its zone vehicles by next-link
    q_in = {k: 0 for k in io}
    in_lanes = sorted({v[0] for v in io.values()})
    for lane in in_lanes:
        try:
            llen = s.lane.getLength(lane)
            z0 = max(0.0, llen - zone_m)
            for vid in s.lane.getLastStepVehicleIDs(lane):
                if s.vehicle.getLanePosition(vid) < z0:
                    continue
                k = _link_of(vid, lane)
                if k is not None and k in q_in:
                    q_in[k] += 1
        except Exception:
            pass
    # q_out: vehicles within zone_m downstream on each movement's outgoing lane
    out = []
    for k, (il, ol) in io.items():
        qo = 0
        try:
            for vid in s.lane.getLastStepVehicleIDs(ol):
                if s.vehicle.getLanePosition(vid) <= zone_m:
                    qo += 1
        except Exception:
            pass
        out.append({"link": k, "in_lane": il, "out_lane": ol,
                    "q_in": q_in[k], "q_out": qo,
                    "cap_in": _lane_zone_cap(s, il, zone_m),
                    "cap_out": _lane_zone_cap(s, ol, zone_m)})
    return out


def intersection_movement_pressure(zone_m: float = 200.0, sumo=None,
                                    normalize: bool = True):
    """PressLight Pi = |Σ_m w_m|, reward = −Pi. Returns (Pi_abs, signed_sum, demands).
    normalize=True → w_m = q_in/cap_in − q_out/cap_out (Eq 1 density form)."""
    dem = movement_demands(zone_m, sumo)
    if normalize:
        ssum = sum(d["q_in"] / d["cap_in"] - d["q_out"] / d["cap_out"] for d in dem)
    else:
        ssum = sum(d["q_in"] - d["q_out"] for d in dem)
    return abs(ssum), ssum, dem


def mp_full_phase_scores(zone_m: float = 200.0, sumo=None):
    """MP-full (PressLight Def 5.3): per phase, Σ over its green movements of the RAW
    (q_in − q_out). Returns (scores[N_PHASES], demands)."""
    dem = movement_demands(zone_m, sumo)
    scores = np.zeros(N_PHASES, dtype=np.float32)
    for p in range(N_PHASES):
        st = GREEN_PHASE_STATES[p]
        for d in dem:
            k = d["link"]
            if k < len(st) and st[k] in _GREEN:
                scores[p] += (d["q_in"] - d["q_out"])
    return scores, dem

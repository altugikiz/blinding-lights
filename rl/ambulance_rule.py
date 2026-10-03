"""
ambulance_rule.py — one shared ambulance-priority rule, layered above any controller.

This is the ONLY emergency mechanism. The old Emergency Priority Layer
(`eval_emergency_priority.py`) stays OFF and is never used together with this rule.

Definitions (verbatim from rl/configs/PROTOCOL_AMBULANCE.md):
- Stop line: the end of the ambulance's approach lane at the controlled junction.
- Detection: the first sim step at which the ambulance is within D metres of the stop
  line, measured along its route.
- Cleared: the first sim step at which the ambulance's rear end has left the internal
  lanes of the controlled junction, i.e. it is on the outgoing edge with lane position
  >= its own length.
- Measurement zone: from 200 m route-distance upstream of the stop line until "cleared".
- Hold-clock start: the instant the request is granted if the required phase is already
  active; otherwise the instant the required phase becomes active after the normal
  yellow transition.

Decision logic is identical for all controllers (observe()/current_forced_phase()).
Actuation differs only in HOW the forced phase is imposed:
  - mode="action" (RL, Max-Pressure through TLSEnv): the caller overrides the agent
    action with current_forced_phase(); sumo_rl applies the normal 3 s yellow and the
    10 s min-green. Holding the phase (re-sending it) overrides max green.
  - mode="tls" (SUMO actuated_y3s, fixed_ts): the rule drives the TLS directly via
    setRedYellowGreenState (min-green 10 s then 3 s yellow then the required green) and
    hands control back with setProgram(..., "y3s") when the request ends.
"""
from __future__ import annotations

from approach_defs import (
    TARGET_TLS, APPROACHES, LINK_MOVEMENTS, GREEN_PHASE_STATES,
)

# approach edge -> all TLS link indices of that approach (for phase tie-break)
_APPROACH_LINKS = {a.edge: a.link_indices for a in APPROACHES.values()}

# Yellow state that follows each green phase (from approach_defs.YELLOW_STATES,
# matched to its preceding green phase by which greens turn to 'y').
YELLOW_AFTER = {
    0: "rrrrGyyyyyrrrrrGyyyyr",   # after phase 0 (Meltem through)
    1: "GrrgyrrrrryGrrgyrrrry",   # after phase 1 (Tram + right turns)
    2: "yyyyrrrrrrryyyyrrrrrr",   # after phase 2 (Baha Sürelsan through)
}

APPROACH_EDGES = {a.edge for a in APPROACHES.values()}
MIN_GREEN = 10
YELLOW_TIME = 3


def transition_yellow(cur_state: str, next_state: str) -> str:
    """Correct pairwise yellow for ANY cur→next green transition: a link that loses
    right of way (green in cur, not green in next) shows 'y'; a link green in both
    stays green; everything else red. (Fixes the non-adjacent 0↔2 case that the fixed
    cyclic YELLOW_AFTER cannot express.)"""
    out = []
    for c, n in zip(cur_state, next_state):
        if c in "Gg" and n not in "Gg":
            out.append("y")
        elif c in "Gg" and n in "Gg":
            out.append(c)
        else:
            out.append("r")
    return "".join(out)


def classify_movement(route_edges):
    """Given an ambulance route (list of edge ids), return
    (approach_edge, out_edge, link_indices, required_phase, supported).

    required_phase = a phase whose state gives ALL the movement's links a protected
    'G'. If no phase gives protected 'G' (permissive 'g' only, or no link), the
    movement is unsupported (required_phase=None, supported=False).
    """
    for i in range(len(route_edges) - 1):
        e, nxt = route_edges[i], route_edges[i + 1]
        if e in APPROACH_EDGES:
            links = [li for li, (f, l, t, mv) in LINK_MOVEMENTS.items()
                     if f == e and t == nxt]
            if not links:
                continue
            # candidate phases: those giving ALL the movement's links a protected 'G'.
            # Tie-break: prefer the phase that gives the WHOLE approach the most
            # protected greens (selects the natural through phase, e.g. phase 2 for
            # baha_north, not the partial tram phase 1).
            app_links = _APPROACH_LINKS.get(e, tuple(links))
            cands = [ph for ph in range(len(GREEN_PHASE_STATES))
                     if all(GREEN_PHASE_STATES[ph][li] == "G" for li in links)]
            req = None
            if cands:
                req = max(cands, key=lambda ph: sum(
                    1 for li in app_links if GREEN_PHASE_STATES[ph][li] == "G"))
            return e, nxt, links, req, (req is not None)
    return None, None, [], None, False


class _AmbRecord:
    __slots__ = ("vid", "approach_edge", "out_edge", "req_phase", "supported",
                 "veh_len", "detection_time", "grant_time", "hold_clock_start",
                 "cleared_time", "expired", "done", "zone_active", "halt_s",
                 "timeloss_entry", "timeloss_zone", "reached", "ever_granted")

    def __init__(self, vid):
        self.vid = vid
        self.approach_edge = None
        self.out_edge = None
        self.req_phase = None
        self.supported = None
        self.veh_len = 5.5
        self.detection_time = None
        self.grant_time = None
        self.hold_clock_start = None
        self.cleared_time = None
        self.expired = False
        self.done = False            # cleared or expired → never granted again
        self.zone_active = False
        self.halt_s = 0.0
        self.timeloss_entry = None
        self.timeloss_zone = 0.0
        self.reached = False         # reached/entered the junction measurement zone
        self.ever_granted = False


class AmbulanceRule:
    """Shared ambulance-priority rule. One instance per episode."""

    def __init__(self, D: float, H: float, mode: str, enabled: bool = True,
                 sample_dt: float = 1.0):
        assert mode in ("action", "tls")
        self.D = float(D)
        self.H = float(H) if H is not None else None
        self.mode = mode
        self.enabled = enabled
        self.records: dict[str, _AmbRecord] = {}
        self.active = None            # vid of the active request
        # intervention metrics
        self.n_granted = 0
        self.n_expired = 0
        self.override_secs = 0.0
        self.tram_postponed = 0
        # tls-mode takeover bookkeeping
        self._green_phase = None
        self._green_since = None
        self._seized = False          # driving the TLS this request
        self._yellow_until = None     # time when yellow (tls mode) finishes
        self._pending_phase = None    # phase to show after yellow (tls mode)
        self._yellow_state = None     # the pairwise yellow string being shown

    # ── helpers ───────────────────────────────────────────────────────────────
    def _rec(self, sumo, vid):
        r = self.records.get(vid)
        if r is None:
            r = _AmbRecord(vid)
            try:
                route = list(sumo.vehicle.getRoute(vid))
                r.approach_edge, r.out_edge, _, r.req_phase, r.supported = \
                    classify_movement(route)
                r.veh_len = sumo.vehicle.getLength(vid)
            except Exception:
                r.supported = False
            self.records[vid] = r
        return r

    def _dist_to_stopline(self, sumo, vid, r):
        """Route distance from the ambulance to the stop line (end of approach edge).
        Returns +inf if not computable or already past the approach edge."""
        try:
            alen = sumo.lane.getLength(r.approach_edge + "_0")
            d = sumo.vehicle.getDrivingDistance(vid, r.approach_edge, alen)
            return d if d >= 0 else -1.0   # negative = already past the stop line
        except Exception:
            return float("inf")

    def _is_cleared(self, sumo, vid, r):
        try:
            edge = sumo.vehicle.getRoadID(vid)
            if edge == r.out_edge:
                return sumo.vehicle.getLanePosition(vid) >= r.veh_len
        except Exception:
            pass
        return False

    def _green_now(self, sumo, phase):
        try:
            return sumo.trafficlight.getRedYellowGreenState(TARGET_TLS) == \
                GREEN_PHASE_STATES[phase]
        except Exception:
            return False

    def _track_actuated_phase(self, sumo, t):
        """Track the underlying green phase + elapsed for tls-mode min-green."""
        try:
            st = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        except Exception:
            return
        gp = None
        for ph, s in GREEN_PHASE_STATES.items():
            if s == st:
                gp = ph
                break
        if gp != self._green_phase:
            self._green_phase = gp
            self._green_since = t

    # ── per-second observe (all modes) ─────────────────────────────────────────
    def observe(self, sumo, t, tram_waiting=False):
        """Update detection / zone metrics / grant / lock / expiry every sim second."""
        if not self._seized:
            self._track_actuated_phase(sumo, t)

        present = set()
        try:
            for vid in sumo.vehicle.getIDList():
                if sumo.vehicle.getTypeID(vid).startswith("ambulance") or \
                        vid.startswith("amb_"):
                    present.add(vid)
        except Exception:
            pass

        # update each present ambulance
        for vid in present:
            r = self._rec(sumo, vid)
            d = self._dist_to_stopline(sumo, vid, r)
            # detection
            if r.detection_time is None and r.approach_edge is not None \
                    and 0 <= d <= self.D:
                r.detection_time = t
            # measurement zone: within 200 m upstream until cleared
            if not r.done:
                in_zone = (r.approach_edge is not None) and (
                    (0 <= d <= 200.0) or self._is_cleared(sumo, vid, r)
                    or (d < 0 and r.zone_active))
                if in_zone:
                    if not r.zone_active:
                        r.zone_active = True
                        r.reached = True
                        try:
                            r.timeloss_entry = sumo.vehicle.getTimeLoss(vid)
                        except Exception:
                            r.timeloss_entry = 0.0
                    try:
                        if sumo.vehicle.getSpeed(vid) < 0.1:
                            r.halt_s += 1.0
                    except Exception:
                        pass
            # clearance + zone time-loss captured for ALL ambulances (OFF and ON),
            # at the clearance instant while the vehicle is still present.
            if r.cleared_time is None and r.reached and \
                    self._is_cleared(sumo, vid, r):
                r.cleared_time = t
                if r.timeloss_entry is not None:
                    try:
                        r.timeloss_zone = max(
                            0.0, sumo.vehicle.getTimeLoss(vid) - r.timeloss_entry)
                    except Exception:
                        pass

        if not self.enabled:
            return

        # ── active request: lock / clear / expiry ──
        if self.active is not None:
            r = self.records[self.active]
            # hold-clock start: when required phase first becomes green
            if r.hold_clock_start is None and self._green_now(sumo, r.req_phase):
                r.hold_clock_start = t
            # cleared?
            alive = self.active in present
            if alive and self._is_cleared(sumo, self.active, r):
                r.cleared_time = t
                r.done = True
                self._end_request(sumo, t)
                return
            if not alive and r.reached:
                # left the network without a recorded clearance on the out edge:
                # treat as ended (not cleared) — recorded by cleared_time=None
                r.done = True
                self._end_request(sumo, t)
                return
            # expiry
            if self.H is not None and r.hold_clock_start is not None \
                    and (t - r.hold_clock_start) >= self.H:
                r.expired = True
                r.done = True
                self.n_expired += 1
                self._end_request(sumo, t)
                return
            # still active
            self.override_secs += 1.0
            if tram_waiting:
                self.tram_postponed += 1
            return

        # ── no active request: grant the nearest detected, supported, not-done amb ──
        best, best_d = None, float("inf")
        for vid in present:
            r = self.records[vid]
            if r.done or not r.supported or r.detection_time is None:
                continue
            d = self._dist_to_stopline(sumo, vid, r)
            if d < 0:
                continue            # already past the stop line; do not grant
            if d < best_d:
                best, best_d = vid, d
        if best is not None:
            r = self.records[best]
            self.active = best
            r.grant_time = t
            r.ever_granted = True
            self.n_granted += 1
            self._seized = False
            self._yellow_until = None
            self._pending_phase = None
            if self._green_now(sumo, r.req_phase):
                r.hold_clock_start = t

    # GREEN_PHASE_STATES index -> y3s program phase index (0 Meltem, 2 Tram, 4 Baha)
    _PROG_PHASE = {0: 0, 1: 2, 2: 4}
    # y3s green-phase minimum durations (GREEN_PHASE_STATES idx -> minDur seconds):
    # Meltem 13, Tram 5, Baha 13 (from sumo/tls_actuated_y3_skip.add.xml)
    _PROG_MINDUR = {0: 13, 1: 5, 2: 13}

    def _end_request(self, sumo, t):
        if self.mode == "tls" and self._seized:
            try:
                st = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
                cur_idx = next((ph for ph, s in GREEN_PHASE_STATES.items()
                                if s == st), None)
                sumo.trafficlight.setProgram(TARGET_TLS, "y3s")
                # align the resumed actuated program to the green currently shown, so
                # the handback does not drop a green to red without a yellow.
                if cur_idx is not None:
                    sumo.trafficlight.setPhase(TARGET_TLS, self._PROG_PHASE[cur_idx])
                    # ADAPTER FIX (Deviation 4): setPhase resets the phase's green clock
                    # to its full default, so the actuated program granted a SECOND
                    # fresh max-green on the phase the rule just held (seed 48 2x: Baha
                    # ran 67 s, cross traffic starved 73 s vs 35 s OFF). Set the
                    # remaining duration so the held green ENDS respecting the program's
                    # own minimum green (no re-extension to max-green, and not cut below
                    # min-green) and then the program resumes via its own yellow/next
                    # logic. Decision logic and D/H/min-green/yellow are unchanged.
                    r = self.records.get(self.active)
                    held = (t - r.hold_clock_start) if (r and r.hold_clock_start
                                                        is not None) else 1e9
                    remaining = max(0.0, self._PROG_MINDUR.get(cur_idx, 10) - held)
                    sumo.trafficlight.setPhaseDuration(TARGET_TLS, remaining)
            except Exception:
                pass
        self._seized = False
        self._yellow_until = None
        self._pending_phase = None
        self.active = None

    # ── action mode: what phase should the agent be forced to? ─────────────────
    def current_forced_phase(self):
        if not self.enabled or self.active is None:
            return None
        return self.records[self.active].req_phase

    # ── tls mode: drive the TLS this second ────────────────────────────────────
    def actuated_apply(self, sumo, t):
        """Impose the required phase on the SUMO-actuated TLS during an active request
        (min-green 10 s on the current phase, then 3 s yellow, then required green)."""
        if self.mode != "tls" or not self.enabled or self.active is None:
            return
        r = self.records[self.active]
        P = r.req_phase
        try:
            if self._green_now(sumo, P) and self._seized:
                sumo.trafficlight.setRedYellowGreenState(
                    TARGET_TLS, GREEN_PHASE_STATES[P])
                return
            if not self._seized:
                cur = self._green_phase
                elapsed = (t - self._green_since) if self._green_since is not None else 0
                if cur == P:
                    sumo.trafficlight.setRedYellowGreenState(
                        TARGET_TLS, GREEN_PHASE_STATES[P])
                    self._seized = True
                    return
                if cur is None:
                    # mid-yellow of the underlying program: wait one tick
                    return
                if elapsed < MIN_GREEN:
                    sumo.trafficlight.setRedYellowGreenState(
                        TARGET_TLS, GREEN_PHASE_STATES[cur])  # hold current green
                    return
                # start yellow transition (correct pairwise yellow cur -> P)
                self._yellow_state = transition_yellow(
                    GREEN_PHASE_STATES[cur], GREEN_PHASE_STATES[P])
                sumo.trafficlight.setRedYellowGreenState(TARGET_TLS, self._yellow_state)
                self._yellow_until = t + YELLOW_TIME
                self._pending_phase = P
                self._seized = True
                return
            # seized, within/after yellow
            if self._yellow_until is not None and t < self._yellow_until:
                sumo.trafficlight.setRedYellowGreenState(
                    TARGET_TLS, self._yellow_state)
                return
            sumo.trafficlight.setRedYellowGreenState(
                TARGET_TLS, GREEN_PHASE_STATES[P])
        except Exception:
            pass

    # ── per-ambulance / per-episode summaries ──────────────────────────────────
    def finalize_timeloss(self, sumo):
        # cleared ambulances already have timeloss_zone captured at clearance; only
        # fill those still in-net at episode end (never cleared).
        for r in self.records.values():
            if r.zone_active and r.cleared_time is None and r.timeloss_entry is not None:
                try:
                    r.timeloss_zone = max(
                        0.0, sumo.vehicle.getTimeLoss(r.vid) - r.timeloss_entry)
                except Exception:
                    pass

    def amb_rows(self):
        out = []
        for r in self.records.values():
            def d(a, b):
                return (a - b) if (a is not None and b is not None) else None
            out.append({
                "vid": r.vid,
                "approach_edge": r.approach_edge,
                "out_edge": r.out_edge,
                "req_phase": r.req_phase,
                "supported": r.supported,
                "detection_time": r.detection_time,
                "grant_time": r.grant_time,
                "hold_clock_start": r.hold_clock_start,
                "cleared_time": r.cleared_time,
                "detection_to_grant": d(r.grant_time, r.detection_time),
                "grant_to_green": d(r.hold_clock_start, r.grant_time),
                "green_to_clearance": d(r.cleared_time, r.hold_clock_start),
                "halt_s_zone": round(r.halt_s, 1),
                "timeloss_zone": round(r.timeloss_zone, 1),
                "reached_zone": r.reached,
                "cleared": r.cleared_time is not None,
                "granted": r.ever_granted,
                "expired": r.expired,
            })
        return out

    def intervention(self):
        return {
            "n_granted": self.n_granted,
            "n_expired": self.n_expired,
            "override_secs": round(self.override_secs, 1),
            "tram_postponed": self.tram_postponed,
        }

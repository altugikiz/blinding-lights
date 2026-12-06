"""
rp_scheduler.py — the ONE shared decision scheduler (PREREGISTRATION §2, §3, Amendment 1 b).

It is the only code that writes the traffic light. Every controller uses it unchanged.

Decision schedule: decisions only in green. First decision at second 8 of a green, then every
5 s; if the next point would pass the phase's max green, the step is shortened so the green ends
exactly at max (at that point "hold" is invalid). A switch a->b runs Y:a->b (3 s) then AR:a->b
(3 s) from the program file (links green in both phases stay green), then green b.

Action mask at a decision point (action index = next phase among P1..P4, PT):
  * any vehicle phase other than the current one: valid;
  * PT as a new phase: valid iff a tram is detected within 100 m and the PT re-lock guard is off;
  * hold (choose current) — vehicle phase: valid iff elapsed < max green;
                           — PT: valid iff a tram is detected and elapsed < 30 s (PT cap);
  * shared 60 s force (Amendment 1 b): if any tram's stop-line wait >= 60 s, the mask becomes
    {PT} (or {hold PT} while in PT before its cap); the PT cap stays absolute.
  * PT re-lock guard (§3): PT ended at its cap while a tram was still detected -> PT unavailable
    until a vehicle phase's green has ended (overridden by the 60 s force).

Timing convention: tick() is called once after every 1 s simulationStep; a signal state set in
tick k is shown from simulation second k+1, so a green that ends after e ticks lasted e seconds.
"""
from __future__ import annotations

import numpy as np
import traci

import rp_config as C

HOLD_FOREVER = 100000.0


class Scheduler:
    def __init__(self, plan: dict, detector):
        self.plan = plan
        self.det = detector
        self.cur = 0                  # current green phase index (P1 at start)
        self.mode = "green"           # green | yellow | allred
        self.elapsed = 0              # seconds of the current green shown so far
        self.next_dec = C.FIRST_DECISION_S
        self.target = None
        self.trans_t = 0
        self.interrupted = None       # vehicle phase that PT interrupted
        self.relock = False
        # logs
        self.greens = []              # dicts: phase, start, dur, end
        self.force_firings = 0
        self.force_events = []        # (t, from_phase)
        self.pt_starts = []           # (t, tram_detected_at_selection, forced)
        self.decisions = 0
        self._green_start = 0.0
        self._last_mask = None

    # ── TLS writes ──────────────────────────────────────────────────────────────
    def _set(self, name: str):
        traci.trafficlight.setPhase(C.TLS, self.plan["index"][name][0])
        traci.trafficlight.setPhaseDuration(C.TLS, HOLD_FOREVER)

    def start(self):
        traci.trafficlight.setProgram(C.TLS, self.plan["program"])
        assert traci.trafficlight.getProgram(C.TLS) == self.plan["program"]
        self._set("P1")
        self._green_start = 0.0

    # ── per-second advance; returns True when a decision is due ─────────────────
    def tick(self, t: float) -> bool:
        if self.mode == "yellow":
            self.trans_t += 1
            if self.trans_t >= C.YELLOW_S:
                self._set(f"AR:{C.PHASES[self.prev]}->{C.PHASES[self.target]}")
                self.mode, self.trans_t = "allred", 0
            return False
        if self.mode == "allred":
            self.trans_t += 1
            if self.trans_t >= C.ALLRED_S:
                self.cur, self.mode, self.elapsed = self.target, "green", 0
                self.next_dec = min(C.FIRST_DECISION_S, C.MAX_GREEN[C.PHASES[self.cur]])
                self._set(C.PHASES[self.cur])
                self._green_start = t
            return False
        self.elapsed += 1
        return self.elapsed >= self.next_dec

    # ── mask ────────────────────────────────────────────────────────────────────
    def mask(self) -> np.ndarray:
        p = C.PHASES[self.cur]
        m = np.zeros(5, dtype=np.float32)
        detected = self.det.tram_detected()
        for i in range(4):
            if i != self.cur:
                m[i] = 1.0
        if self.cur == C.PT:
            m[C.PT] = 1.0 if (detected and self.elapsed < C.MAX_GREEN["PT"]) else 0.0
        else:
            m[self.cur] = 1.0 if self.elapsed < C.MAX_GREEN[p] else 0.0
            m[C.PT] = 1.0 if (detected and not self.relock) else 0.0
        self.forced_now = False
        if self.det.tram_max_wait() >= C.TRAM_FORCE_S:
            if self.cur != C.PT:
                m[:] = 0.0; m[C.PT] = 1.0; self.forced_now = True
            elif self.elapsed < C.MAX_GREEN["PT"]:
                m[:] = 0.0; m[C.PT] = 1.0
        self._last_mask = m
        return m

    # ── apply a (valid) action at a decision point ─────────────────────────────
    def apply(self, action: int, t: float) -> None:
        m = self._last_mask
        assert m is not None and m[action] > 0.5, f"invalid action {action} under mask {m}"
        self.decisions += 1
        if action == self.cur:                                    # hold
            self.next_dec = min(self.elapsed + C.DECISION_STEP_S,
                                C.MAX_GREEN[C.PHASES[self.cur]])
            self._last_mask = None
            return
        # switch
        if self.forced_now:
            self.force_firings += 1
            self.force_events.append((t, C.PHASES[self.cur]))
        if action == C.PT:
            self.interrupted = self.cur
            self.pt_starts.append((t, bool(self.det.tram_detected()), bool(self.forced_now)))
        if self.cur == C.PT:
            # PT ending at its cap with a tram still detected -> re-lock guard
            if self.elapsed >= C.MAX_GREEN["PT"] and self.det.tram_detected():
                self.relock = True
        else:
            self.relock = False          # a vehicle phase's green has ended
        self.greens.append({"phase": C.PHASES[self.cur], "start": self._green_start,
                            "dur": self.elapsed, "end": t})
        self.prev, self.target = self.cur, action
        self._set(f"Y:{C.PHASES[self.cur]}->{C.PHASES[action]}")
        self.mode, self.trans_t = "yellow", 0
        self._last_mask = None

    def finish(self, t: float):
        if self.mode == "green":
            self.greens.append({"phase": C.PHASES[self.cur], "start": self._green_start,
                                "dur": self.elapsed, "end": t, "truncated": True})

    def state(self) -> dict:
        """Scheduler state available to controllers (no traffic information)."""
        return {"cur": self.cur, "elapsed": self.elapsed, "interrupted": self.interrupted}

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

Design v2 (PREREGISTRATION Amendment 4 B; design="v2"): max-red service guarantee. For each
vehicle phase p, r_p = seconds since the decision that switched away from p (P2-P4 count from
t = 0 until first served). At a decision point, p is overdue iff p is not current, r_p >= R_p
(rp_config.MAXRED_R) and p has demand (DetectorInterface.phase_demand > 0). If the 60 s tram force
does not restrict the mask and a phase is overdue, the one with the largest r_p - R_p (ties: lower
index) is the only valid action — ENFORCED only when maxred_enforce=True (the RL); otherwise it is
tracked in SHADOW mode (counted, never applied), so baselines stay byte-identical to v1.
With design="v1" (default) none of this runs.

v3 exploratory (PREREGISTRATION Amendment 5; forced_green="actuated", design="v2", max-red ENFORCED
only — inert otherwise; default forced_green="fixed" = v2, unchanged): a green started by an
enforced max-red restriction ("forced green") is actuated. At each of its decision points
(unchanged schedule: 8 s, then every 5 s, last step shortened to max green) the municipal replica's
extension test (rp_controllers.MunicipalReplica.extends, frozen g_p / d_det from
frozen_baselines.yaml) is applied: if it holds and elapsed < max green, the mask is {hold} only;
otherwise (gap-out or max green) the forced actuation ends and the ordinary v2 mask applies from
that decision point on. Precedence: 60 s tram force > forced-green extension > max-red of another
phase (deferred while an extension holds).

Timing convention: tick() is called once after every 1 s simulationStep; a signal state set in
tick k is shown from simulation second k+1, so a green that ends after e ticks lasted e seconds.
"""
from __future__ import annotations

import numpy as np
import traci

import rp_config as C

HOLD_FOREVER = 100000.0


class Scheduler:
    def __init__(self, plan: dict, detector, design: str = "v1", maxred_enforce: bool = False,
                 forced_green: str = "fixed"):
        assert design in C.DESIGNS, design
        assert forced_green in C.FORCED_GREENS, forced_green
        assert forced_green == "fixed" or design == "v2", "forced_green='actuated' needs design v2"
        self.plan = plan
        self.det = detector
        self.design = design
        self.maxred_enforce = bool(maxred_enforce) and design == "v2"
        # v3 (Amendment 5): active only where max-red is enforced (the RL); for a baseline
        # (shadow mode) a forced green never occurs, so the flag is inert there.
        self.forced_green = forced_green
        self.fx_on = forced_green == "actuated" and self.maxred_enforce
        self.fx_rule = None
        if self.fx_on:
            from rp_controllers import MunicipalReplica
            self.fx_rule = MunicipalReplica(*C.replica_extension_params())
        self.fx = None                # phase index of the current (or pending) forced green
        self.fx_hold_now = False      # mask at this decision point = forced extension {hold}
        self.fx_starts = 0            # forced greens started
        self.fx_ext_points = 0        # decision points held by the forced extension
        self.fx_end = {"gap": 0, "max": 0, "tram_force": 0, "other": 0, "episode_end": 0}
        self.fx_log = []              # per forced green: phase, start, actuated_s, end, extensions
        self._fx_ext_cur = 0
        # v2 max-red state (unused in v1)
        self.now = 0.0
        self.last_end = {0: None, 1: 0.0, 2: 0.0, 3: 0.0}   # P1 is green at t = 0
        self.maxred_now = None        # phase index the max-red rule selects at this decision
        self.maxred_firings = 0       # enforced restrictions (RL)
        self.maxred_by_phase = [0, 0, 0, 0]
        self.maxred_events = []       # (t, phase, r_p)
        self.shadow_points = 0        # shadow: decision points where max-red would restrict
        self.shadow_differs = 0       # shadow: ... and the controller chose another action
        self.shadow_by_phase = [0, 0, 0, 0]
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
        self.now = t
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
        if self.design == "v2":
            self.maxred_now = None
            force_restricts = self.det.tram_max_wait() >= C.TRAM_FORCE_S and (
                self.cur != C.PT or self.elapsed < C.MAX_GREEN["PT"])
            if not force_restricts:
                p = self.overdue()
                if p is not None:
                    self.maxred_now = p
                    if self.maxred_enforce:
                        m[:] = 0.0; m[p] = 1.0
            if self.fx_on:
                self._forced_green_mask(m, force_restricts)
        self._last_mask = m
        return m

    # ── v3 forced actuated green (Amendment 5.2) ───────────────────────────────────
    def _forced_green_mask(self, m: np.ndarray, force_restricts: bool) -> None:
        """Apply the forced-green extension to the v2 mask `m` in place (v3 only)."""
        self.fx_hold_now = False
        if self.fx is None or self.fx != self.cur or self.now >= C.SIM_SECONDS:
            return
        if force_restricts:
            # the 60 s tram force has precedence; its mask stands unchanged. The forced
            # actuation ends when this green ends (apply()).
            return
        if self.elapsed < C.MAX_GREEN[C.PHASES[self.cur]] and self.fx_rule.extends(self.cur, self.det):
            m[:] = 0.0
            m[self.cur] = 1.0
            self.maxred_now = None       # max-red of another phase is deferred, not fired
            self.fx_hold_now = True
            return
        # gap-out or max green: normal control resumes at this decision point (m = v2 mask)
        self._fx_finish("max" if self.elapsed >= C.MAX_GREEN[C.PHASES[self.cur]] else "gap")

    def _fx_finish(self, reason: str) -> None:
        self.fx_end[reason] += 1
        self.fx_log.append({"phase": C.PHASES[self.fx], "start": self._green_start,
                            "actuated_s": self.elapsed if self.fx == self.cur else 0,
                            "end": reason, "extensions": self._fx_ext_cur})
        self.fx = None
        self._fx_ext_cur = 0

    # ── max-red (v2) ────────────────────────────────────────────────────────────
    def red_time(self, i: int) -> float:
        """r_p of vehicle phase i at the current second (0 while i is green)."""
        if i == self.cur or self.last_end[i] is None:
            return 0.0
        return self.now - self.last_end[i]

    def overdue(self):
        """The overdue phase with the largest r_p - R_p (ties -> lower index), or None.
        Demand is read only for phases already past R_p (no extra reads otherwise)."""
        best = None
        for i in range(4):
            if i == self.cur:
                continue
            ex = self.red_time(i) - C.MAXRED_R[C.PHASES[i]]
            if ex < 0:
                continue
            if self.det.phase_demand(C.PHASES[i]) <= 0:
                continue
            if best is None or ex > best[0]:
                best = (ex, i)
        return None if best is None else best[1]

    # ── apply a (valid) action at a decision point ─────────────────────────────
    def apply(self, action: int, t: float) -> None:
        m = self._last_mask
        assert m is not None and m[action] > 0.5, f"invalid action {action} under mask {m}"
        self.decisions += 1
        # v3: does this decision execute an ENFORCED max-red restriction (-> forced green)?
        maxred_forced = self.fx_on and self.maxred_now is not None
        if self.fx_on and self.fx_hold_now:
            assert action == self.cur, "forced extension mask allows hold only"
            self.fx_ext_points += 1
            self._fx_ext_cur += 1
            self.fx_hold_now = False
        if self.design == "v2" and self.maxred_now is not None:
            p = self.maxred_now
            if self.maxred_enforce:
                self.maxred_firings += 1
                self.maxred_by_phase[p] += 1
                self.maxred_events.append((t, C.PHASES[p], self.red_time(p)))
            else:
                self.shadow_points += 1
                self.shadow_by_phase[p] += 1
                self.shadow_differs += int(action != p)
            self.maxred_now = None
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
            self.last_end[self.cur] = t  # v2 max-red: p's green ends at this decision
        self.greens.append({"phase": C.PHASES[self.cur], "start": self._green_start,
                            "dur": self.elapsed, "end": t})
        if self.fx_on:
            if self.fx is not None and self.fx == self.cur:
                # the forced green ends by a switch while still actuated (only the 60 s tram
                # force can do this, since an extension mask allows hold only)
                self._fx_finish("tram_force" if self.forced_now else "other")
            if maxred_forced:
                # the switch executes an enforced max-red restriction: the new green is forced
                self.fx = action
                self.fx_starts += 1
                self._fx_ext_cur = 0
        self.prev, self.target = self.cur, action
        self._set(f"Y:{C.PHASES[self.cur]}->{C.PHASES[action]}")
        self.mode, self.trans_t = "yellow", 0
        self._last_mask = None

    def finish(self, t: float):
        if self.mode == "green":
            self.greens.append({"phase": C.PHASES[self.cur], "start": self._green_start,
                                "dur": self.elapsed, "end": t, "truncated": True})
        if self.fx_on and self.fx is not None:
            self._fx_finish("episode_end")      # forced green still running at 3600 s

    def fx_summary(self) -> dict:
        """v3 per-episode forced-green counts (Amendment 5.6)."""
        n = len(self.fx_log)
        act = [g["actuated_s"] for g in self.fx_log]
        return {"fx_starts": self.fx_starts, "fx_ext_points": self.fx_ext_points,
                "fx_extended": sum(1 for g in self.fx_log if g["extensions"] > 0),
                **{f"fx_end_{k}": v for k, v in self.fx_end.items()},
                "fx_actuated_s_total": sum(act),
                "fx_actuated_s_mean": round(sum(act) / n, 3) if n else ""}

    def state(self) -> dict:
        """Scheduler state available to controllers (no traffic information)."""
        return {"cur": self.cur, "elapsed": self.elapsed, "interrupted": self.interrupted}

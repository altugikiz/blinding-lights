"""
alt_controller.py (branch confirm) — fixed ALTERNATION baseline "ALT".

Alternates between the Meltem-through phase (0) and the Baha-through phase (2), switching as
soon as min green (10 s) allows; same yellow and decision interval as the other controllers;
max green is irrelevant (set very large so it never forces). The tram-service rule (T_max 60 s,
as for the RL models) is active: once a tram has waited >= T_max at the stop line and a switch
is allowed, ALT serves the Tram+rights phase (1) once, then resumes the 0<->2 alternation.

Driven through evaluation.run_episode exactly like MaxPressureController (kind "mp"):
pass an ALTController instance as `mp_ctrl`; run_episode calls select_action()/after_step().
Reads tram wait itself (env tram mask not used), so it is self-contained.
"""
from __future__ import annotations
import numpy as np
import traci

from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from tls_env import ZoneFeatureComputer, MaxGreenEnforcer

PHASE_MELTEM = 0   # Meltem through
PHASE_TRAM = 1     # Tram + rights
PHASE_BAHA = 2     # Baha through


class ALTController:
    def __init__(self, min_green: int = 10, delta_time: int = 5, t_max: float = 60.0):
        self.delta_time = delta_time
        self.t_max = t_max
        self._enforcer = MaxGreenEnforcer(max_green=10**9, delta_time=delta_time,
                                          min_green=min_green, n_phases=3, enforce=True)
        self._zone_feats: ZoneFeatureComputer | None = None
        self._wait_state: dict = {}
        self._tram_max: float = 0.0
        self._last_through: int = PHASE_BAHA   # so the first voluntary through switch goes to 0

    def reset(self):
        self._enforcer.reset()
        self._zone_feats = ZoneFeatureComputer(traci)
        self._zone_feats.initialize()
        self._wait_state = {}
        self._tram_max = 0.0
        self._last_through = PHASE_BAHA

    def after_step(self, sumo_client=None):
        self._enforcer.update(traci)
        gp = self._enforcer._last_green_phase
        if gp in (PHASE_MELTEM, PHASE_BAHA):
            self._last_through = gp

    def select_action(self, sumo_client=None, env=None) -> int:
        mask = self._enforcer.get_mask()
        cur = self._enforcer._last_green_phase
        if cur is None:
            cur = self._enforcer.current_phase_index(traci)
        # update the per-tram stop-line wait (once per decision, like the env for RL)
        if self._zone_feats is not None:
            self._tram_max = self._zone_feats.tram_max_stopline_wait(
                self._wait_state, self.delta_time)
        switch_allowed = float(np.asarray(mask).sum()) > 1.0
        if not switch_allowed:
            return cur if cur is not None else PHASE_MELTEM
        # tram-service rule (same T_max as RL): serve phase 1 if a tram has waited >= T_max
        if self._tram_max >= self.t_max and mask[PHASE_TRAM] > 0.5:
            return PHASE_TRAM
        # otherwise alternate between the two through phases
        if cur == PHASE_MELTEM:
            return PHASE_BAHA
        if cur == PHASE_BAHA:
            return PHASE_MELTEM
        # coming from the tram phase (or start): take the through phase not done last
        return PHASE_MELTEM if self._last_through == PHASE_BAHA else PHASE_BAHA

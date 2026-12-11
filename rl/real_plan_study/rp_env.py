"""
rp_env.py — gymnasium environment for the RL controller of the real-plan study (§4a).

Uses the shared episode core (rp_episode.RPEpisode: SUMO, DetectorInterface, Scheduler,
metrics), so an RL episode executes exactly the code path of every other controller.

* action  : Discrete(5) = next phase among P1..P4, PT at a decision point (D1)
* mask    : the Scheduler's exact mask, exposed by action_masks() (D2)
* obs     : 31 features, DetectorInterface.rl_observation (D3)
* reward  : final-configuration zone pressure out − in − (w−1)·n_tram, w = 30, divided by σ,
            computed at the end of each decision step (D5/D6)
* episode : 3600 s; the time limit is a truncation (SB3 bootstraps on it, as the final config)

Training mode (train=True), as rl/train_study_d.py Stage3DemandEnv / TLSEnv: every reset draws a
demand level from {1,1.5,2,2.5,3} and a demand seed from 1 100 005–1 599 999, plus a random 1 h
tram window in 06:30–20:30 (make_tram_routes.py --provisional, routes cut to the v2s edges),
all from ONE generator numpy default_rng(1000 + seed). SUMO --seed = the training seed.
Evaluation mode: fixed scenario / density / demand seed / tram window file.

An action invalid under the exact mask (possible only in SB3's unmasked warm-up) is replaced by
'hold' if valid, else the lowest valid index; replacements are counted per episode.

design="v2" (PREREGISTRATION Amendment 4): the episode core runs with design v2 and max-red
ENFORCED in the mask (maxred_enforce=True by default; the σ probe passes False so the fixed-time
reference keeps its frozen behaviour); v2 observation and reward
r = (−in − backlog − (w−1)·n_tram)/σ; every step's info carries the EXECUTED action and the exact
mask of the next state (for the replay buffer). WITHDRAWN (Amendment 4 corrigendum 1; kept, disabled
by default via deadlock_termination=False): training-only deadlock termination —
if no car arrived for >= 300 s and cars in network + backlog >= 20 at the end of a step, the step
is terminal (terminated=True) and its reward gets the penalty r_T × ⌈(3600 − t)/5⌉.

forced_green="actuated" (v3 exploratory, PREREGISTRATION Amendment 5; design v2 only): the episode
core runs the forced actuated green; observation, reward and everything else are v2. Each step
records whether its mask was a forced extension (last_step_fx, for the trainer's action log).
Default "fixed" = v2, unchanged.
"""
from __future__ import annotations

import gzip
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

import math

import gymnasium as gym
import numpy as np

import rp_config as C
import rp_demand
from rp_episode import RPEpisode

_NET_EDGES = None


def _net_edges():
    global _NET_EDGES
    if _NET_EDGES is None:
        _NET_EDGES = {e.get("id") for e in ET.parse(gzip.open(C.NET)).getroot().findall("edge")
                      if e.get("function") != "internal"}
    return _NET_EDGES


class RPEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, sigma: float, train: bool = True, seed: int = 0, scenario: str = "main",
                 density: str | None = None, demand_seed: int | None = None,
                 window: str | None = None, w: float = C.TRAM_WEIGHT, design: str = "v1",
                 maxred_enforce: bool = True, deadlock_termination: bool = False,
                 forced_green: str = "fixed"):
        super().__init__()
        assert forced_green in C.FORCED_GREENS, forced_green
        assert forced_green == "fixed" or design == "v2", "forced_green='actuated' needs design v2"
        self.forced_green = forced_green
        # Amendment 4 E is withdrawn (corrigendum 1): off by default; tests only
        self.deadlock_termination = bool(deadlock_termination)
        assert design in C.DESIGNS, design
        self.design = design
        self.maxred_enforce = maxred_enforce and design == "v2"
        self.sigma, self.train, self.seed_, self.scenario, self.w = sigma, train, seed, scenario, w
        self.density, self.demand_seed, self.window = density, demand_seed, window
        self.observation_space = gym.spaces.Box(0.0, 1.0, shape=(C.OBS_DIM,), dtype=np.float32)
        self.action_space = gym.spaces.Discrete(5)
        self.rng = np.random.default_rng(1000 + seed)
        self.rng_state_before_reset = None
        self.tmp = Path(tempfile.mkdtemp(prefix="rp_train_")) if train else None
        self.ep = None
        self.ep_info = {}
        self.last_episode = None
        self._mask = None
        self._files = []

    # ── demand / trams ──────────────────────────────────────────────────────────
    def _tram_file(self) -> str:
        fmt = "%H:%M"
        ws, we = datetime.strptime("06:30", fmt), datetime.strptime("20:30", fmt)
        latest = int((we - ws).total_seconds()) - 3600
        off = int(self.rng.integers(0, latest + 1))
        start = ws + timedelta(seconds=off)
        out = self.tmp / f"tram_{start.strftime('%H%M%S')}_{off}.rou.xml"
        cmd = [sys.executable, str(C.RL / "make_tram_routes.py"), "--sim-start", start.strftime(fmt),
               "--sim-end", (start + timedelta(hours=1)).strftime(fmt), "--out-file", str(out),
               "--provisional"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=60,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if r.returncode != 0:
            raise RuntimeError(r.stderr)
        tree = ET.parse(out)
        for rt in tree.getroot().findall("route"):
            rt.set("edges", " ".join(e for e in rt.get("edges").split() if e in _net_edges()))
        tree.write(out)
        self.ep_info["tram_window_start"] = start.strftime("%H:%M")
        return str(out)

    def _episode_files(self):
        if self.train:
            level = float(self.rng.choice(C.TRAIN_LEVELS))
            dseed = int(self.rng.integers(C.TRAIN_DEMAND_SEED_LO, C.TRAIN_DEMAND_SEED_HI + 1))
            dem = rp_demand.main_file(level, dseed, out_dir=self.tmp)
            self.ep_info.update(level=level, demand_seed=dseed)
            tram = self._tram_file()
            self._files = [dem, tram]
            return dem, tram, self.seed_
        dem = rp_demand.demand_file(self.scenario, self.density, self.demand_seed)
        self.ep_info.update(level=C.LEVELNUM[self.density], demand_seed=self.demand_seed)
        return dem, str(C.TRAM_FILES[self.window]), self.demand_seed

    def _cleanup_files(self):
        for f in self._files:
            try:
                Path(f).unlink()
            except OSError:
                pass
        self._files = []

    # ── gym API ─────────────────────────────────────────────────────────────────
    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self._close_episode()
        self.rng_state_before_reset = self.rng.bit_generator.state
        self.ep_info = {"invalid_actions": 0}
        if self.design == "v2":
            self.ep_info.update(terminated_deadlock=0, executed=[0] * 5)
        dem, tram, sumo_seed = self._episode_files()
        sc = "main" if self.train else self.scenario
        self.ep = RPEpisode(sc, [dem, tram], sumo_seed=sumo_seed, demand_file=dem,
                            design=self.design, maxred_enforce=self.maxred_enforce,
                            forced_green=self.forced_green)
        self.ep.start()
        if not self.ep.advance():
            raise RuntimeError("episode ended before the first decision")
        return self._obs(), {"action_mask": self._mask.copy()}

    def _obs(self):
        st = self.ep.sched.state()
        self._mask = self.ep.sched.mask()
        return self.ep.det.rl_observation(st["cur"], st["elapsed"])

    def action_masks(self) -> np.ndarray:
        return self._mask.copy()

    def step(self, action):
        a = int(action)
        # pre-step mask and 60 s force state, read by the trainer's action log (no effect on
        # the dynamics)
        self.last_step_mask = self._mask.copy()
        self.last_step_forced = self.ep.det.tram_max_wait() >= C.TRAM_FORCE_S
        self.last_step_maxred = (self.design == "v2" and self.ep.sched.maxred_enforce
                                 and self.ep.sched.maxred_now is not None)
        self.last_step_fx = bool(self.ep.sched.fx_hold_now)     # v3 forced extension step
        if self._mask[a] < 0.5:
            self.ep_info["invalid_actions"] += 1
            cur = self.ep.sched.cur
            a = cur if self._mask[cur] > 0.5 else int(np.flatnonzero(self._mask > 0.5)[0])
        self.ep.sched.apply(a, self.ep.t)
        due = self.ep.advance()
        reward = self.ep.det.rl_reward_raw(self.w) / self.sigma
        if self.design == "v2":
            return self._step_v2(a, due, reward)
        if due:
            return self._obs(), reward, False, False, {"action_mask": self._mask.copy()}
        # time limit reached -> truncation
        st = self.ep.sched.state()
        obs = self.ep.det.rl_observation(st["cur"], st["elapsed"])
        self._close_episode()
        return obs, reward, False, True, {"action_mask": np.ones(5, dtype=np.float32),
                                          "episode_metrics": self.last_episode}

    # ── v2 (Amendment 4) ────────────────────────────────────────────────────────
    def deadlocked(self) -> bool:
        """E: no car arrival for >= 300 s while cars in network + backlog >= 20."""
        det = self.ep.det
        if self.ep.t - det.last_car_arrival < C.DEADLOCK_NO_ARRIVAL_S:
            return False
        return det.cars_in_network() + det.backlog() >= C.DEADLOCK_MIN_VEH

    @staticmethod
    def deadlock_penalty(reward: float, t: float) -> tuple[float, int]:
        """Terminal reward r_T + r_T × n_rem, n_rem = ⌈(3600 − t) / 5⌉."""
        n_rem = int(math.ceil((C.SIM_SECONDS - t) / C.DECISION_STEP_S))
        return reward + reward * n_rem, n_rem

    def _step_v2(self, a: int, due: bool, reward: float):
        self.ep_info["executed"][a] += 1
        info = {"executed_action": a}
        if due:
            obs = self._obs()
            info["action_mask"] = self._mask.copy()
            if self.train and self.deadlock_termination and self.deadlocked():
                t = self.ep.t
                total, n_rem = self.deadlock_penalty(reward, t)
                self.ep_info.update(terminated_deadlock=1, deadlock_t=t, deadlock_n_rem=n_rem,
                                    deadlock_reward_raw_scaled=reward)
                self._close_episode()
                info["episode_metrics"] = self.last_episode
                return obs, total, True, False, info
            return obs, reward, False, False, info
        # time limit reached -> truncation (bootstrapped): exact mask of the final state
        st = self.ep.sched.state()
        obs = self.ep.det.rl_observation(st["cur"], st["elapsed"])
        info["action_mask"] = self.ep.sched.mask().copy()
        self._close_episode()
        info["episode_metrics"] = self.last_episode
        return obs, reward, False, True, info

    def _close_episode(self):
        if self.ep is not None and not getattr(self.ep, "_closed", False):
            m = self.ep.finish()
            self.ep._closed = True
            self.last_episode = {**self.ep_info, **m}
            if self.train:
                self._cleanup_files()
        self.ep = None

    def close(self):
        if self.ep is not None:
            try:
                self._close_episode()
            except Exception:
                pass
        if self.tmp is not None:
            shutil.rmtree(self.tmp, ignore_errors=True)

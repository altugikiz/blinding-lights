"""s_env.py - simplified RL environment for the real-plan junction (EXPLORATORY).

Same simulation core as every other controller (RPEpisode, Scheduler, DetectorInterface).
Differences from rp_env.RPEnv (v1-v3), each switchable so that it can be ablated:

  tram_rule=True   trams are served by the SAME fixed rule as the baselines (rp_controllers.MPpTSP:
                   select PT at the first valid decision, hold it while valid). The agent only
                   chooses among the 4 vehicle phases; the reward has no tram term.
             False the agent also chooses PT and the reward has the v2/v3 tram term (w = 30).
  integral=True    reward = time integral over the decision step of -(cars in zone + backlog),
                   in units of 5 s, and the step reports its length (for gamma ** (dt / 5)).
             False v2/v3 reward: one snapshot at the end of the step, whatever its length.
  forced=False     no max-red rule and no forced green (what the baselines get).
          True     the v3 mask (max-red + actuated forced green).

Observation: the unchanged 31 features of design v2 (information parity, PREREGISTRATION 3).
PROVISIONAL demand and network (CLAUDE.md).
"""
from __future__ import annotations

import fast_traci  # noqa: F401  (must come first: registers libsumo as traci)

import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

import rp_config as C
import rp_demand
import rp_episode
from rp_env import _net_edges

REWARD_SCALE = 10.0          # constant divisor, only keeps targets in a convenient range
# Seeds that must never be used while developing: Phase C test, v3 test, reserved final test.
FORBIDDEN_SEEDS = (set(range(10001, 10021)) | set(range(20001, 20021))
                   | set(range(30001, 30021)))


class _NoMetrics(rp_episode.Collector):
    """Training only: skip the per-second metric/safety bookkeeping (no effect on dynamics)."""

    def step(self, t):
        return


def close_quietly(ep):
    try:
        ep.finish()
    except Exception:
        fast_traci.libsumo.close()


class SimpleEnv:
    def __init__(self, seed=0, tram_rule=True, integral=True, forced=False, levels=None):
        self.tram_rule, self.integral, self.forced = tram_rule, integral, forced
        self.n_actions = 4 if tram_rule else 5
        self.levels = levels or C.TRAIN_LEVELS
        self.rng = np.random.default_rng(1000 + seed)
        self.sumo_seed = seed
        self.tmp = Path(tempfile.mkdtemp(prefix="simple_"))
        self.ep = None

    # -- training demand: same generator, levels, seed range and tram windows as v1-v3 --
    def _files(self):
        level = float(self.rng.choice(self.levels))
        dseed = int(self.rng.integers(C.TRAIN_DEMAND_SEED_LO, C.TRAIN_DEMAND_SEED_HI + 1))
        dem = rp_demand.main_file(level, dseed, out_dir=self.tmp)
        off = int(self.rng.integers(0, 13 * 60 + 1))              # start 06:30 .. 19:30
        cache = self.tmp / f"tram_{off}.rou.xml"
        if not cache.exists():
            t0 = 6 * 60 + 30 + off
            hm = lambda m: f"{m // 60:02d}:{m % 60:02d}"          # noqa: E731
            r = subprocess.run([sys.executable, str(C.RL / "make_tram_routes.py"), "--sim-start",
                                hm(t0), "--sim-end", hm(t0 + 60), "--out-file", str(cache),
                                "--provisional"], capture_output=True, text=True,
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            if r.returncode != 0:
                raise RuntimeError(r.stderr)
            tree = ET.parse(cache)
            for rt in tree.getroot().findall("route"):
                rt.set("edges", " ".join(e for e in rt.get("edges").split() if e in _net_edges()))
            tree.write(cache)
        self.level = level
        return dem, str(cache)

    def reset(self):
        if self.ep is not None:
            close_quietly(self.ep)
        dem, tram = self._files()
        orig, rp_episode.Collector = rp_episode.Collector, _NoMetrics
        try:
            self.ep = make_episode([dem, tram], self.sumo_seed, dem, self.forced)
        finally:
            rp_episode.Collector = orig
        self.dem = dem
        self._hook()
        return self._to_decision()

    def _hook(self):
        det, tick = self.ep.det, self.ep.det.tick
        self._acc, self._sec = 0.0, 0

        def tick2(t):
            tick(t)
            self._acc -= det.zf._incoming_zone_count(C.ZONE_M) \
                - det.zf.tram_zone_count(C.ZONE_M) + det.backlog()
            self._sec += 1
        if self.integral:
            det.tick = tick2

    def _to_decision(self):
        """Advance to the next decision the AGENT has to take. Returns (obs, mask, done)."""
        while self.ep.advance():
            m = self.ep.sched.mask()
            if self.tram_rule and m[C.PT] > 0.5:
                self.ep.sched.apply(C.PT, self.ep.t)             # baselines' tram rule
                continue
            st = self.ep.sched.state()
            obs = self.ep.det.rl_observation(st["cur"], st["elapsed"])
            return obs, m[: self.n_actions].copy(), False
        st = self.ep.sched.state()
        return (self.ep.det.rl_observation(st["cur"], st["elapsed"]),
                self.ep.sched.mask()[: self.n_actions].copy(), True)

    def step(self, a):
        """-> obs, reward, time_limit, mask, dt_seconds. time_limit is a truncation (bootstrap)."""
        self._acc, self._sec, t0 = 0.0, 0, self.ep.t
        self.ep.sched.apply(int(a), t0)
        obs, mask, done = self._to_decision()
        dt = self.ep.t - t0
        if self.integral:
            r = self._acc / 5.0 / REWARD_SCALE
        else:
            r = self.ep.det.rl_reward_raw_v2(1.0 if self.tram_rule else C.TRAM_WEIGHT) / 12.9444
        if mask.sum() < 0.5:
            mask = np.ones_like(mask)
        return obs, float(r), done, mask, float(dt)

    def close(self):
        if self.ep is not None:
            close_quietly(self.ep)
        shutil.rmtree(self.tmp, ignore_errors=True)


def make_episode(files, sumo_seed, dem, forced, loops=()):
    ep = rp_episode.RPEpisode("main", files, sumo_seed=sumo_seed, demand_file=dem, design="v2",
                              loop_distances=loops, maxred_enforce=forced,
                              forced_green="actuated" if forced else "fixed")
    ep.start()
    return ep


def evaluate(policy, density, seed, window, tram_rule=True, forced=False, loops=(),
             scenario="main", allow_test_seeds=False):
    """One full episode with all metrics. policy(obs, mask, sched_state, det) -> action."""
    if seed in FORBIDDEN_SEEDS and not allow_test_seeds:
        raise RuntimeError(f"seed {seed} is a test seed; refused during development")
    dem = rp_demand.demand_file(scenario, density, seed)
    ep = make_episode([dem, str(C.TRAM_FILES[window])], seed, dem, forced, loops)
    while ep.advance():
        m = ep.sched.mask()
        st = ep.sched.state()
        if tram_rule and m[C.PT] > 0.5:
            a = C.PT
        else:
            a = int(policy(ep.det.rl_observation(st["cur"], st["elapsed"]), m, st, ep.det))
        ep.sched.apply(a, ep.t)
    return {"density": density, "seed": seed, "window": window, **ep.finish()}

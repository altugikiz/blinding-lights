"""
m2_diag.py — Max-Pressure gridlock decomposition at 3x (M2).

Runs Max-Pressure in the LEGACY "shared" mode at 3x, seed 42, detects the onset
of gridlock (getIDCount crosses 300), and dumps at that instant:
  - per-lane zone queue + head-vehicle connection index + which phases discharge it
  - phase pressure under the buggy "shared" counting vs the fixed "headlink" counting
  - green-phase share accumulated so far
Then prints the final network state.
"""
from __future__ import annotations
import os, sys, types, tempfile
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci

import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv
from max_pressure import MaxPressureController
from approach_defs import GREEN_PHASE_STATES, LINK_MOVEMENTS, TARGET_TLS
import pressure as P

GREEN = ("G", "g")


def phases_for_link(hl):
    if hl is None:
        return []
    return [p for p in range(3) if hl < len(GREEN_PHASE_STATES[p]) and GREEN_PHASE_STATES[p][hl] in GREEN]


def dump_decomp(tag, sim_t, phase_secs):
    demands = P.lane_demands(200.0)
    sh, _ = P.compute_phase_pressure(200.0, mode="shared")
    hl, _ = P.compute_phase_pressure(200.0, mode="headlink")
    print(f"\n  ── decomposition @ {tag} (sim t={sim_t:.0f}s) ──")
    print(f"  {'lane':<18}{'appr':<12}{'cnt':>4}{'head_link':>10}{'movement':<12}{'serves_phases'}")
    for d in sorted(demands, key=lambda x: x['approach']):
        mv = LINK_MOVEMENTS.get(d['head_link'], ('', '', '', '?'))[3] if d['head_link'] is not None else '-'
        ph = phases_for_link(d['head_link'])
        print(f"  {d['lane']:<18}{d['approach']:<12}{d['count']:>4}{str(d['head_link']):>10}"
              f"  {mv:<12}{ph}")
    print(f"\n  phase pressure  SHARED (buggy)  = [{sh[0]:.0f}, {sh[1]:.0f}, {sh[2]:.0f}]  -> argmax {int(np.argmax(sh))}")
    print(f"  phase pressure  HEADLINK (fixed) = [{hl[0]:.0f}, {hl[1]:.0f}, {hl[2]:.0f}]  -> argmax {int(np.argmax(hl))}")
    tot = sum(phase_secs.values()) or 1
    print(f"  green-phase share so far: ph0={phase_secs[0]/tot:.2f} ph1={phase_secs[1]/tot:.2f} ph2={phase_secs[2]/tot:.2f}")


def main():
    print("=" * 78)
    print("M2  MAX-PRESSURE GRIDLOCK DECOMPOSITION — 3x, seed 42, LEGACY 'shared' mode")
    print("=" * 78)
    tram = ev.generate_tram_routes("08:00", "09:00")
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=60, min_green=10, yellow_time=3, delta_time=5,
                    sim_seconds=3600, sumo_seed=42, use_trams=False)
    env = TLSEnv(net_file=ev.NET_FILE, route_file=ev.ROUTE_3X, cfg=cfg, tram_route_file=tram)
    inner = env._inner

    phase_secs = {0: 0, 1: 0, 2: 0}
    sim_t = [0.0]
    onset = {"done": False}
    orig = inner._sumo_step.__func__
    def patched(self):
        orig(self)
        sim_t[0] = float(self.sumo.simulation.getTime())
        try:
            st = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
            for idx, ps in GREEN_PHASE_STATES.items():
                if st == ps:
                    phase_secs[idx] += 1
                    break
        except Exception:
            pass
        if not onset["done"]:
            try:
                if self.sumo.vehicle.getIDCount() > 300:
                    dump_decomp("GRIDLOCK ONSET (in_net>300)", sim_t[0], phase_secs)
                    onset["done"] = True
            except Exception:
                pass
    inner._sumo_step = types.MethodType(patched, inner)

    mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60, delta_time=5, mode="shared")
    obs, _ = env.reset()
    mp.reset()
    # decomposition early (t~600s) for reference too
    dumped_early = {"done": False}
    done = False
    while not done:
        a = mp.select_action()
        obs, _, te, tr, _ = env.step(a)
        mp.after_step()
        if not dumped_early["done"] and sim_t[0] >= 600:
            dump_decomp("t=600s (pre-gridlock reference)", sim_t[0], phase_secs)
            dumped_early["done"] = True
        done = te or tr
    n_net = inner.sumo.vehicle.getIDCount()
    n_exp = inner.sumo.simulation.getMinExpectedNumber()
    env.close()
    tot = sum(phase_secs.values()) or 1
    print(f"\n  FINAL: in_net={n_net} backlog={max(0,n_exp-n_net)} "
          f"green-share ph0={phase_secs[0]/tot:.2f} ph1={phase_secs[1]/tot:.2f} ph2={phase_secs[2]/tot:.2f}")
    try: os.unlink(tram)
    except OSError: pass


if __name__ == "__main__":
    main()

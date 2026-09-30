"""
s5_v2.py — V2 tram-service breakdown for ONE V2 model over its Q2 grid.

Per tram (all episodes): junction control delay (JCD) and max consecutive stop-line
wait, classified as:
  (c) incidental  : max_wait < 2 s   (crossed on an already-active/green phase)
  (a) voluntary   : 2 s <= max_wait < T_max (policy served before the mask would fire)
  (b) mask-forced : max_wait >= T_max (=60 s; the mask forces phase 1)
Writes results/s5/<label>_<window>.csv (one row per tram).
"""
from __future__ import annotations
import argparse, os, types
from pathlib import Path
import pandas as pd

import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from approach_defs import TRAM_APPROACHES

T_MAX = 60.0
NEAR = 12.0
CKPT = {"V2_s0": "models/stage1/V2_s0/ck_40000_steps.zip",
        "V2_s1": "models/stage1/V2_s1/ck_50000_steps.zip",
        "V2_s2": "models/stage1/V2_s2/ck_150000_steps.zip"}
WINDOWS = {"0809": ("08:00", "09:00"), "1700": ("17:00", "18:00")}
DENS = ["1x", "2x", "3x"]
SEEDS = list(range(42, 52))


def run_one(model, dens, seed, tram):
    from junction_control_delay import JunctionControlDelayTracker
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=60, min_green=10, yellow_time=3, delta_time=5,
                    sim_seconds=3600, sumo_seed=seed, use_trams=False,
                    tram_service_mask=True, tram_t_max=T_MAX)
    env = TLSEnv(net_file=ev.NET_FILE, route_file=ev.ROUTE_BY_DENSITY[dens], cfg=cfg,
                 tram_route_file=tram)
    inner = env._inner
    jcd = {"t": None}
    wait_acc, max_wait = {}, {}
    def upd_wait(sumo):
        waiting = set()
        for ta in TRAM_APPROACHES.values():
            lane = ta["lane"]
            try:
                L = sumo.lane.getLength(lane)
            except Exception:
                L = ta["length_m"]
            for v in sumo.lane.getLastStepVehicleIDs(lane):
                try:
                    pos = sumo.vehicle.getLanePosition(v); spd = sumo.vehicle.getSpeed(v)
                except Exception:
                    continue
                if (L - pos) <= NEAR and spd < 0.1:
                    wait_acc[v] = wait_acc.get(v, 0.0) + 1.0
                    max_wait[v] = max(max_wait.get(v, 0.0), wait_acc[v])
                    waiting.add(v)
        for v in list(wait_acc):
            if v not in waiting:
                wait_acc[v] = 0.0
    tracker = JunctionControlDelayTracker(inner.sumo) if False else None
    from junction_control_delay import JunctionControlDelayTracker as JT
    orig = inner._sumo_step.__func__
    tr_obj = {"jcd": None}
    def patched(self):
        orig(self)
        t = float(self.sumo.simulation.getTime())
        if tr_obj["jcd"] is not None:
            tr_obj["jcd"].step(t)
        upd_wait(self.sumo)
    inner._sumo_step = types.MethodType(patched, inner)
    obs, _ = env.reset()
    tr_obj["jcd"] = JT(inner.sumo)
    done = False
    while not done:
        a, _ = model.predict(obs, deterministic=True)
        obs, _, te, trunc, _ = env.step(int(a))
        done = te or trunc
    tr_obj["jcd"].flush_active(3600.0)
    env.close()
    rows = []
    for r in tr_obj["jcd"].results():
        if not r.get("is_tram"):
            continue
        vid = r["vid"]; mw = max_wait.get(vid, 0.0); delay = r["control_delay_s"]
        cat = "incidental" if mw < 2 else ("mask_forced" if mw >= T_MAX else "voluntary")
        rows.append({"density": dens, "seed": seed, "vid": vid, "delay": delay,
                     "max_wait": mw, "category": cat, "incomplete": bool(r.get("incomplete"))})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True, choices=list(CKPT))
    ap.add_argument("--window", required=True, choices=list(WINDOWS))
    args = ap.parse_args()
    out = Path("results/s5"); out.mkdir(parents=True, exist_ok=True)
    of = out / f"{args.label}_{args.window}.csv"
    if of.exists():
        return
    model = MaskedDQN.load(CKPT[args.label])
    ws, we = WINDOWS[args.window]
    tram = ev.generate_tram_routes(ws, we)
    allrows = []
    for dens in DENS:
        for seed in SEEDS:
            for r in run_one(model, dens, seed, tram):
                r.update(label=args.label, window=args.window)
                allrows.append(r)
    try: os.unlink(tram)
    except OSError: pass
    pd.DataFrame(allrows).to_csv(of, index=False)


if __name__ == "__main__":
    main()

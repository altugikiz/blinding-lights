"""
d4_branch.py — D4 reward audit by counterfactual branching (diagnostic only).

A base trajectory (controller B) runs on a validation episode and its decisions are recorded.
For a branch point t0 and every VALID action a there, a fresh SUMO episode replays the recorded
base decisions exactly up to t0 (episodes are deterministic, D2; the replay asserts identical
decision times), applies a at t0, and continues for H seconds under a fixed continuation policy
(mp:headlink, which never gridlocks on these cells). (traci saveState/loadState is NOT used: after
loadState, vehicles the route reader had already read ahead are never re-inserted — checked.)

Per branch:
  * RL reward: the per-decision raw reward (out − in − 29·n_tram, as rp_env, read at every
    decision in the horizon) and its discounted return  G = Σ_k γ^k r_k / σ  (γ = 0.99,
    σ = sigma.json); r1 = the first reward (the one the action at t0 receives) and its in/out;
  * true waiting: Σ over seconds of (halting cars in the network + cars not yet inserted) [veh·s];
    arrivals within the horizon.
If the reward is a faithful proxy, actions with higher G should have lower true waiting.

Usage: python d4_branch.py <base_spec> <density> <seed> <t1,t2,...> <H_s> <out_csv>
Validation seeds only. Parallel over branches (MAX_WORKERS=4 processes).
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import diag_core  # noqa: E402,F401  (puts the study code on sys.path)
GAMMA = 0.99
MAX_WORKERS = 4


def _base(spec, dens, seed):
    import diag_core as D
    dem, tram = D.eval_files(dens, seed)
    row, dec, _, _, _ = D.run(spec, dem, tram, seed)
    return [(d["t"], d["act"], d["mask"], d["cur"]) for d in dec]


def _branch(dens, seed, actions, t0, a0, H):
    import diag_core as D
    import traci
    import rp_config as C
    sigma = json.load(open(C.RES / "sigma.json"))["sigma"]
    dem, tram = D.eval_files(dens, seed)
    cont = D.build("mp:headlink")
    ep = D.TraceEpisode("main", [dem, tram], sumo_seed=seed, demand_file=dem)
    ep.start()
    k = 0
    while ep.advance():
        m = ep.sched.mask()
        t, a, _, _ = actions[k]
        assert ep.t == t, (ep.t, t)
        if t >= t0:
            break
        ep.sched.apply(a, ep.t)
        k += 1
    assert m[a0] > 0.5
    zone = {ap: ep.det.zone_count(ap) for ap in ("baha_north", "baha_south", "meltem_east", "meltem_west")}
    tstart = ep.t
    ep.sched.apply(a0, ep.t)
    rewards, firsts = [], None
    wait_s = back_s = arr = 0
    while True:
        due = False
        while ep.t < min(C.SIM_SECONDS, tstart + H):
            traci.simulationStep()
            ep.t = float(traci.simulation.getTime())
            ep.det.tick(ep.t)
            ep.col.step(ep.t)
            arr += sum(1 for v in traci.simulation.getArrivedIDList() if not v.startswith("tram"))
            wait_s += sum(1 for v in traci.vehicle.getIDList()
                          if not v.startswith("tram") and traci.vehicle.getSpeed(v) < 0.1)
            back_s += sum(1 for v in traci.simulation.getPendingVehicles() if not v.startswith("tram"))
            if ep.sched.tick(ep.t):
                due = True
                break
        if not due:
            break
        zf = ep.det.zf
        r = ep.det.rl_reward_raw()
        if firsts is None:
            firsts = (zf._incoming_zone_count(C.ZONE_M), zf._outgoing_zone_count(C.ZONE_M), ep.t - tstart)
        rewards.append(r)
        m = ep.sched.mask()
        ep.sched.apply(int(cont.decide(m, ep.sched.state(), ep.det)), ep.t)
    traci.close()
    G = sum(GAMMA ** i * r / sigma for i, r in enumerate(rewards))
    return {"t0": tstart, **{f"zone_{k}": v for k, v in zone.items()},
            "G": round(G, 3), "n_dec": len(rewards), "r1_raw": rewards[0] if rewards else "",
            "r1_in": firsts[0] if firsts else "", "r1_out": firsts[1] if firsts else "",
            "r1_dt": firsts[2] if firsts else "",
            "mean_r_raw": round(sum(rewards) / len(rewards), 3) if rewards else "",
            "halt_veh_s": wait_s, "backlog_veh_s": back_s, "true_wait_veh_s": wait_s + back_s,
            "arrived": arr}


def main():
    if sys.argv[1] == "--branch":
        dens, seed, t0, a0, H, af = sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5]), \
            float(sys.argv[6]), sys.argv[7]
        actions = json.load(open(af))
        print(json.dumps(_branch(dens, seed, actions, t0, a0, H)))
        return
    import rp_config as C
    spec, dens, seed = sys.argv[1], sys.argv[2], int(sys.argv[3])
    times = sorted(float(x) for x in sys.argv[4].split(","))
    H, out = float(sys.argv[5]), Path(sys.argv[6])
    actions = _base(spec, dens, seed)
    af = out.with_name(out.stem + f"_{Path(spec.split(':', 1)[-1]).parent.name or spec.replace(':', '-')}_{dens}_{seed}_actions.json")
    json.dump(actions, open(af, "w"))
    jobs = []
    for t0 in times:
        d = next(x for x in actions if x[0] >= t0)
        for a in [i for i in range(5) if d[2][i] == "1"]:
            jobs.append((d[0], a, d[3], d[1]))

    def one(j):
        t0, a, cur, base_a = j
        r = subprocess.run([sys.executable, __file__, "--branch", dens, str(seed), str(t0), str(a),
                            str(H), str(af)], capture_output=True, text=True)
        line = [l for l in r.stdout.splitlines() if l.startswith("{")]
        if r.returncode or not line:
            return {"t0": t0, "action": C.PHASES[a], "error": r.stderr[-400:]}
        return {"base": spec.split("/")[-2] if "/" in spec else spec, "density": dens, "seed": seed,
                "cur": C.PHASES[cur], "base_action": C.PHASES[base_a], "action": C.PHASES[a],
                "is_hold": int(a == cur), **json.loads(line[-1])}

    with ThreadPoolExecutor(MAX_WORKERS) as ex:
        rows = list(ex.map(one, jobs))
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    new = not out.exists()
    with open(out, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows(rows)
    for r in rows:
        print({k: r.get(k) for k in ("t0", "action", "is_hold", "G", "r1_raw", "true_wait_veh_s", "arrived", "error")})


if __name__ == "__main__":
    main()

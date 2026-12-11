"""Diagnostic (STEP 3 deadlock test follow-up): car-arrival gaps in the scripted Meltem-only v2 training episode (seed 4101, max-red disabled). Read-only; output phase_b_v2_tests/deadlock_arrival_gaps.json."""
import sys, json
sys.path.insert(0, "/Users/altugikiz/Documents/GitHub/blinding-lights/rl/real_plan_study")
sys.path.insert(0, "/Users/altugikiz/Documents/GitHub/blinding-lights/rl/real_plan_study/diag")
import traci, rp_detectors, diag_core as D
from rp_env import RPEnv
arr = []
orig = rp_detectors.DetectorInterface.tick
def tick(self, t):
    orig(self, t)
    n = sum(1 for v in traci.simulation.getArrivedIDList() if not v.startswith("tram"))
    if n: arr.append((t, n))
rp_detectors.DetectorInterface.tick = tick
env = RPEnv(sigma=12.9444, train=True, seed=4101, design="v2", maxred_enforce=False)
env.reset(); ctrl = D.Scripted("skip_P3P4", seed=7)
done = False; snaps = []
while not done:
    a = ctrl.decide(env.action_masks(), env.ep.sched.state(), env.ep.det)
    _, r, term, trunc, _ = env.step(a); done = term or trunc
    if not done and int(env.ep.t) % 300 < 14:
        snaps.append((env.ep.t, env.ep.det.cars_in_network(), env.ep.det.backlog(), env.ep.t - env.ep.det.last_car_arrival))
ts = [t for t, _ in arr]
gaps = sorted(((b - a), a, b) for a, b in zip(ts, ts[1:]))[-8:]
bins = {}
for t, n in arr: bins[int(t // 300) * 300] = bins.get(int(t // 300) * 300, 0) + n
print(json.dumps({"level": env.last_episode["level"], "arrived": env.last_episode["n_arrived_cars"],
  "largest_gaps(gap,from,to)": gaps, "arrivals_per_300s": bins, "snapshots(t,cars,backlog,since_last)": snaps[-6:]}, indent=0))
env.close()

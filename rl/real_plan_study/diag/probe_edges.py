"""
probe_edges.py — run one validation episode with a controller and dump every vehicle on the
given edges at the given times (read-only). Used by D3 to find what blocks the exit lanes.
Usage: python probe_edges.py <ctrl_spec> <density> <seed> <t1,t2,...> <edge1,edge2,...> <out.csv>
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diag_core as D                                  # noqa: E402
import traci                                           # noqa: E402


def main():
    spec, dens, seed = sys.argv[1], sys.argv[2], int(sys.argv[3])
    times = [float(x) for x in sys.argv[4].split(",")]
    edges = sys.argv[5].split(",")
    out = Path(sys.argv[6])
    dem, tram = D.eval_files(dens, seed)
    ctrl = D.build(spec)
    ep = D.TraceEpisode("main", [dem, tram], sumo_seed=seed, demand_file=dem,
                        loop_distances=ctrl.loop_distances)
    ep.start()
    rows = []
    left = sorted(times)
    while ep.advance():
        while left and ep.t >= left[0]:
            for e in edges:
                for li in range(traci.edge.getLaneNumber(e)):
                    lane = f"{e}_{li}"
                    L = traci.lane.getLength(lane)
                    for v in traci.lane.getLastStepVehicleIDs(lane):
                        ld = traci.vehicle.getLeader(v, 200.0)
                        r = traci.vehicle.getRoute(v)
                        nl = traci.vehicle.getNextLinks(v)
                        rows.append({"t": ep.t, "lane": lane, "lane_len": round(L, 1), "veh": v,
                                     "pos": round(traci.vehicle.getLanePosition(v), 1),
                                     "speed": round(traci.vehicle.getSpeed(v), 2),
                                     "wait": traci.vehicle.getWaitingTime(v),
                                     "route_last": r[-1], "route_idx": traci.vehicle.getRouteIndex(v),
                                     "route_len": len(r),
                                     "arrival_pos": traci.vehicle.getArrivalPos(v) if hasattr(traci.vehicle, "getArrivalPos") else "",
                                     "next_link": nl[0][0] if nl else "",
                                     "leader": ld[0] if ld else "", "gap": round(ld[1], 1) if ld else "",
                                     "stop_state": traci.vehicle.getStopState(v)})
            left.pop(0)
        m = ep.sched.mask()
        a = int(ctrl.decide(m, ep.sched.state(), ep.det))
        ep.sched.apply(a, ep.t)
        if not left:
            break
    traci.close()
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {out}")


if __name__ == "__main__":
    main()

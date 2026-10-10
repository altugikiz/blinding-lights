"""
make_v2net_routes.py (branch v2-junction-only) — cut passenger routes to the reduced
junction-only network sumo/v2/osm.net.xml.gz.

Why not tools/route/cutRoutes.py alone: cutRoutes drops a vehicle whose city-wide route
touches the kept edges in two DISCONNECTED places (e.g. it departs on a kept departure
edge far away, then later crosses the junction). Those are genuine junction crossers, so
dropping them makes the per-approach "crossing" counts disagree with
rl/results/demand_saturation.md. This cutter instead, for every original vehicle, emits
the maximal contiguous run of kept edges that CONTAINS the junction crossing (approach edge
immediately followed by its junction outgoing edge); vehicles with no crossing but a kept
run keep their longest kept run. Departure times are free-flow shifted using the ORIGINAL
network (sum of edge_length/edge_speed for the edges before the run start), i.e. the
vehicle reaches the reduced-network boundary when it would have in free flow — the same
intent as cutRoutes --orig-net. Connected single-segment routes only (no teleports).
"""
from __future__ import annotations
import os, sys, argparse
import xml.etree.ElementTree as ET
from collections import defaultdict
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
sys.path.insert(0, os.path.dirname(__file__))
import sumolib
from approach_defs import LINK_MOVEMENTS, APPROACHES

AE = {a.edge: n for n, a in APPROACHES.items()}
OUT = defaultdict(dict)
for _i, (_f, _l, _t, _mv) in LINK_MOVEMENTS.items():
    if _f in AE and not _mv.startswith("tram"):
        OUT[_f][_t] = _mv


def kept_edges(rednet):
    return {e.getID() for e in sumolib.net.readNet(rednet).getEdges()
            if not e.getID().startswith(":")}


def has_crossing(seg):
    for i in range(len(seg) - 1):
        if seg[i] in OUT and seg[i + 1] in OUT[seg[i]]:
            return True
    return False


def runs_of_kept(edges, kept):
    runs, i, n = [], 0, len(edges)
    while i < n:
        if edges[i] in kept:
            j = i
            while j < n and edges[j] in kept:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    return runs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig-net", required=True)
    ap.add_argument("--red-net", required=True)
    ap.add_argument("--in-routes", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--src-label", required=True)
    a = ap.parse_args()
    onet = sumolib.net.readNet(a.orig_net)
    kept = kept_edges(a.red_net)

    def ff(eid):  # free-flow travel time of an original edge
        try:
            e = onet.getEdge(eid)
            return e.getLength() / max(e.getSpeed(), 0.1)
        except Exception:
            return 0.0

    root = ET.parse(a.in_routes).getroot()
    vtypes = root.findall("vType")
    named_routes = {r.get("id"): r.get("edges", "")
                    for r in root.findall("route") if r.get("id")}
    out_veh = []
    for v in root.findall("vehicle"):
        rt = v.find("route")
        if rt is not None:
            edges = rt.get("edges", "").split()
        elif v.get("route") in named_routes:
            edges = named_routes[v.get("route")].split()
        else:
            continue
        runs = runs_of_kept(edges, kept)
        if not runs:
            continue
        cross = [r for r in runs if has_crossing(edges[r[0]:r[1]])]
        chosen = cross[0] if cross else max(runs, key=lambda r: r[1] - r[0])
        seg = edges[chosen[0]:chosen[1]]
        shift = sum(ff(e) for e in edges[:chosen[0]])
        dep = float(v.get("depart", 0)) + shift
        out_veh.append((dep, v.get("id"), v.get("type", "veh_passenger"), seg))
    out_veh.sort(key=lambda x: x[0])

    with open(a.out, "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        f.write(f"<!-- Junction-only (branch v2-junction-only) cut of {a.src_label}.\n")
        f.write(f"     Produced by rl/make_v2net_routes.py from source {a.in_routes}\n")
        f.write(f"     onto reduced net {a.red_net}; departs free-flow shifted using\n")
        f.write(f"     orig net {a.orig_net}. Each vehicle = its kept contiguous run\n")
        f.write(f"     containing the junction crossing. PROVISIONAL synthetic demand. -->\n")
        f.write("<routes>\n")
        for vt in vtypes:
            f.write("  " + ET.tostring(vt, encoding="unicode").strip() + "\n")
        for dep, vid, vtype, seg in out_veh:
            f.write(f'  <vehicle id="{vid}" type="{vtype}" depart="{dep:.2f}" '
                    f'departLane="best" departSpeed="max">\n')
            f.write(f'    <route edges="{" ".join(seg)}"/>\n')
            f.write("  </vehicle>\n")
        f.write("</routes>\n")
    print(f"wrote {a.out}: {len(out_veh)} vehicles")


if __name__ == "__main__":
    main()

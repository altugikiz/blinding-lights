"""demand.py - demand for a multi-junction network (PROVISIONAL, synthetic).

    python rl/multi/demand.py sumo/multi/j2/config.json       # writes demand_base.json

Cars: the 1x synthetic osmWebWizard demand of the full network (sumo/osm.passenger.rou.xml) is cut
to the region. Each part of a route inside the region becomes one trip, so both junctions get
turning volumes from one consistent source. NOT measured counts. Level k gives round(k * count)
vehicles per route with independent uniform departures in the hour (as rl/make_v2_demand.py).
When municipal counts arrive, only demand_base.json has to be replaced.

Trams: T3 weekday timetable at the stop Meltem (sumo/data/*.tsv). Dwell time and tram length are
nominal values (PROVISIONAL), as in rl/make_tram_routes.py.
"""
from __future__ import annotations

import collections
import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

import numpy as np
import sumolib

REPO = Path(__file__).resolve().parents[2]
TRAM_TYPE = ('<vType id="tram" vClass="tram" length="33.0" maxSpeed="19.44" accel="1.0" decel="3.0" '
             'guiShape="rail"/>')                                 # as sumo/v2/v2.tram.*.rou.xml
DWELL_S = 20                                                      # nominal, not measured
WAY = re.compile(r"(#\d+|-AddedO\w+Edge).*$")


def signed_way(edge_id):
    return WAY.sub("", edge_id)


def extract(cfg_dir):
    """Cut the full-network synthetic routes to the region -> [{edges, count}]."""
    cfg = json.loads((cfg_dir / "config.json").read_text(encoding="utf-8"))
    rep = json.loads((cfg_dir / "net_report.json").read_text(encoding="utf-8"))
    net = sumolib.net.readNet(str(cfg_dir / "net.net.xml.gz"))
    old = sumolib.net.readNet(str(REPO / "sumo" / "osm.net.xml.gz"))
    box = cfg["box"]
    stub_way = rep["stubs"]                                       # new numeric id -> OSM way
    by_way = collections.defaultdict(list)
    for e in net.getEdges():
        if e.allows("passenger"):
            w = signed_way(e.getID())
            for c in cfg.get("closed", []):                       # second part of a split way
                if w.lstrip("-") == c["way"] + "1":
                    w = w[:-1]
            by_way[w].append(e)

    @lru_cache(None)
    def new_edge(eid):
        """Edge of the new network that contains the middle of an old edge, or None."""
        e = old.getEdge(eid)
        shape = e.getShape()
        x, y = sumolib.geomhelper.positionAtShapeOffset(shape, e.getLength() / 2)
        lon, lat = old.convertXY2LonLat(x, y)
        if not (box[0] <= lat <= box[2] and box[1] <= lon <= box[3]):
            return None
        p = net.convertLonLat2XY(lon, lat)
        c = [(sumolib.geomhelper.distancePointToPolygon(p, n.getShape()), n.getID())
             for n in by_way.get(signed_way(eid), [])]
        return min(c)[1] if c and min(c)[0] < 15 else None

    def stub(way, node, out):
        for sid, w in stub_way.items():
            for s in (sid, "-" + sid):
                if w == way and net.hasEdge(s):
                    e = net.getEdge(s)
                    if (e.getFromNode() if out else e.getToNode()) == node:
                        return s
        return None

    def bridge(runs, edges):
        """Join two parts of a route when only edges without a match lie between them (inside a
        joined junction, or merged into a neighbour) and the new path is about as long."""
        out = []
        for run in runs:
            if out:
                (i, a), (k, b) = out[-1][-1], run[0]
                gap = sum(old.getEdge(e).getLength() for e in edges[i + 1:k])
                leg, cost = net.getShortestPath(net.getEdge(a), net.getEdge(b),
                                                vClass="passenger")
                if leg is not None:
                    extra = sum(e.getLength() for e in leg[1:-1])
                    if abs(extra - gap) < 60 + 0.2 * gap:
                        stats["gaps bridged"] += 1
                        out[-1] += run
                        continue
                stats["gaps not bridged"] += 1
            out.append(run)
        return out

    counts, stats = collections.Counter(), collections.Counter()
    for v in ET.parse(REPO / "sumo" / "osm.passenger.rou.xml").getroot().findall("vehicle"):
        edges = v.find("route").get("edges").split()
        runs, run = [], []
        for k, e in enumerate(edges + [None]):
            n = new_edge(e) if e else None
            if n:
                run.append((k, n))
            elif run:
                runs.append(run)
                run = []
        if cfg.get("bridge_gaps"):
            runs = bridge(runs, edges)
        stats["vehicles"] += 1
        for run in runs:
            path = []
            for _, n in run:
                if path and path[-1] == n:
                    continue
                if not path:
                    path = [n]
                    continue
                leg, cost = net.getShortestPath(net.getEdge(path[-1]), net.getEdge(n),
                                                vClass="passenger")
                if leg is None or cost > 1600:
                    path = None
                    break
                path += [e.getID() for e in leg[1:]]
            if not path:
                stats["unmapped"] += 1
                continue
            a, b = run[0][0], run[-1][0]
            if a > 0:
                s = stub(signed_way(edges[a - 1]).lstrip("-"), net.getEdge(path[0]).getFromNode(),
                         False)
                path = ([s] if s else []) + path
            if b + 1 < len(edges):
                s = stub(signed_way(edges[b + 1]).lstrip("-"), net.getEdge(path[-1]).getToNode(),
                         True)
                path = path + ([s] if s else [])
            first = net.getEdge(path[0])
            if (cfg.get("bridge_gaps") and len(path) > 1 and first.getLength() < 10
                    and first.getFromNode().getType() == "traffic_light"):
                path.pop(0)                      # no room to enter right behind a junction
            if sum(net.getEdge(e).getLength() for e in path) < 150:
                stats["shorter than 150 m, dropped"] += 1
                continue
            counts[" ".join(path)] += 1
            stats["trips"] += 1
    return {"status": "PROVISIONAL",
            "source": "sumo/osm.passenger.rou.xml (synthetic osmWebWizard demand, not counts)",
            "verified": False, "stats": dict(stats),
            "routes": [{"edges": r, "count": c} for r, c in sorted(counts.items())]}


def read_times(name):
    with open(REPO / "sumo" / "data" / name, encoding="utf-8") as f:
        rows = list(csv.reader(f, delimiter="\t"))
    col = [h.strip().upper() for h in rows[0]].index("MELTEM")
    out = []
    for r in rows[1:]:
        if len(r) > col and ":" in r[col]:
            h, m, *_ = r[col].split(":")
            out.append(int(h) * 3600 + int(m) * 60)
    return out


def trams(cfg, begin, end):
    """Tram vehicles of the window [begin, end) s after midnight, shifted to t = 0."""
    veh = []
    for d in cfg["trams"]:
        for t in read_times(d["timetable"]):
            dep = t - begin - d["lead_s"]
            if not 0 <= dep < end - begin:
                continue
            stops = []
            for s in d["stops"]:
                until = f' until="{t - begin}"' if s.get("timetable") == "departure" else ""
                stops.append(f'<stop lane="{s["lane"]}" endPos="{s["end"]}" duration="{DWELL_S}"'
                             f'{until}/>')
            veh.append((dep, f'<vehicle id="T_{d["id"]}_{t}" type="tram" depart="{dep}" '
                             f'departSpeed="max"><route edges="{d["edges"]}"/>{"".join(stops)}'
                             f'</vehicle>'))
    return veh


def write_routes(path, cfg, base, level, seed, begin_s, hour=3600):
    """One episode file: cars (level, seed) and trams (window). Same arguments, same file."""
    rng = np.random.default_rng(seed)
    veh = []
    for k, r in enumerate(base["routes"]):
        for i, t in enumerate(rng.uniform(0, hour, round(level * r["count"]))):
            veh.append((t, f'<vehicle id="c{k}_{i}" type="car" depart="{t:.2f}" departLane="best" '
                           f'departSpeed="max"><route edges="{r["edges"]}"/></vehicle>'))
    veh += trams(cfg, begin_s, begin_s + hour)
    veh.sort(key=lambda v: (v[0], v[1]))
    body = "\n".join(v for _, v in veh)
    Path(path).write_text(f'<routes>\n<!-- PROVISIONAL synthetic demand, level {level}, seed {seed} '
                          f'-->\n<vType id="car" vClass="passenger"/>\n{TRAM_TYPE}\n{body}\n'
                          f'</routes>\n', encoding="utf-8")
    return len(veh)


if __name__ == "__main__":
    d = Path(sys.argv[1]).resolve().parent
    b = extract(d)
    (d / "demand_base.json").write_text(json.dumps(b, indent=0, ensure_ascii=False) + "\n",
                                        encoding="utf-8")
    print(b["stats"], len(b["routes"]), "routes")

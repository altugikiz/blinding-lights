"""build_net.py - build a multi-junction SUMO network from the committed OSM extract.

    python rl/multi/build_net.py sumo/multi/j2/config.json

The config names the OSM ways to keep, where they are cut, the signalised junctions (by OSM node
id) and the speed limits. Nothing is guessed by netconvert: no ramps, no signals, no joins other
than the listed ones. Residential streets that meet a kept road become short stubs, so that cars can
enter and leave there (no signal, normal give-way rules).

PROVISIONAL network: OSM geometry. Lane counts come from the config block `lanes` (each entry with
source and date); edges not listed there keep the OSM tag or the netconvert type default. Output: <config dir>/net.net.xml.gz and net_report.json.
"""
from __future__ import annotations

import collections
import gzip
import json
import math
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STUB_M = 70.0                     # length of a residential stub
ROADS = {"primary", "primary_link", "secondary", "secondary_link", "tertiary", "residential",
         "unclassified"}


def sumo_home():
    if "SUMO_HOME" in os.environ:
        return Path(os.environ["SUMO_HOME"])
    import sumo
    return Path(sumo.SUMO_HOME)


def tags(e):
    return {k.get("k"): k.get("v") for k in e.findall("tag")}


def dist(a, b):
    return math.hypot((a[0] - b[0]) * 111000, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))


def load_osm(path):
    root = ET.parse(gzip.open(path)).getroot()
    nodes = {n.get("id"): (float(n.get("lat")), float(n.get("lon"))) for n in root.iter("node")}
    ways = {}
    for w in root.iter("way"):
        refs = [x.get("ref") for x in w.iter("nd") if x.get("ref") in nodes]
        if len(refs) > 1:
            ways[w.get("id")] = (tags(w), refs)
    rels = [r for r in root.iter("relation") if tags(r).get("type") == "restriction"]
    return nodes, ways, rels


def new_node(nodes, lat, lon):
    new = f"{9 * 10**11 + sum(k.startswith('9000') and len(k) == 12 for k in nodes):d}"
    nodes[new] = (lat, lon)
    return new


def border_node(nodes, a, b, box):
    """Node where segment a-b crosses the box border."""
    (la, lo), (lb, lp) = nodes[a], nodes[b]
    inside = lambda f: (box[0] <= la + (lb - la) * f <= box[2]  # noqa: E731
                        and box[1] <= lo + (lp - lo) * f <= box[3])
    lo_f, hi_f, first = 0.0, 1.0, inside(0.0)
    for _ in range(40):
        mid = (lo_f + hi_f) / 2
        lo_f, hi_f = (mid, hi_f) if inside(mid) == first else (lo_f, mid)
    return new_node(nodes, la + (lb - la) * lo_f, lo + (lp - lo) * lo_f)


def select(cfg, nodes, ways):
    """Return {new way id: (tags, refs)}: kept main roads cut to the box, tram, stubs."""
    box = cfg["box"]                                   # [lat_min, lon_min, lat_max, lon_max]
    inside = lambda n: box[0] <= nodes[n][0] <= box[2] and box[1] <= nodes[n][1] <= box[3]  # noqa
    main = {}
    for i, (t, refs) in ways.items():
        named = t.get("name") in cfg["keep_names"] and t.get("highway") in ROADS
        if not (named or i in cfg["keep_ways"] or i in cfg["tram_ways"]) or i in cfg["drop_ways"]:
            continue
        runs, run = [], []                             # longest part inside the box
        for k, n in enumerate(refs):
            if k and inside(n) != inside(refs[k - 1]):
                cut = border_node(nodes, refs[k - 1], n, box)
                run.append(cut)
                if not inside(n):
                    runs.append(run)
                    run = []
            if inside(n):
                run.append(n)
        length = lambda q: sum(dist(nodes[a], nodes[b]) for a, b in zip(q, q[1:]))  # noqa: E731
        best = max(runs + [run], key=length)
        if len(best) > 1 and length(best) > 1:
            main[i] = (t, best)
    on_main = collections.Counter(n for i, (t, r) in main.items() if "highway" in t for n in r)
    degree = collections.Counter(n for i, (t, r) in ways.items()
                                 if t.get("highway") in ROADS for n in set(r))
    stubs = {}
    for i, (t, refs) in ways.items():
        if i in main or t.get("highway") not in ("residential", "unclassified"):
            continue
        for k, n in enumerate(refs):
            if n not in on_main or n in cfg["no_stub_at"]:
                continue
            for step in (1, -1):
                part, length, j = [n], 0.0, k + step
                while 0 <= j < len(refs) and length < STUB_M and refs[j] not in on_main:
                    length += dist(nodes[part[-1]], nodes[refs[j]])
                    part.append(refs[j])
                    if degree[refs[j]] > 1:
                        break
                    j += step
                end = nodes[part[-1]]
                close = any(dist(end, nodes[q]) < 15 for q in on_main)   # frontage loop
                if len(part) > 1 and length > 8 and not close:
                    if step < 0:
                        part.reverse()
                    stubs[f"{i}_{len(stubs)}"] = (t, part)
    return main, stubs


def cut_ends(nodes, stubs, ids):
    """Shorten stub geometry to STUB_M so that no stub reaches another road."""
    for sid, (t, refs) in list(stubs.items()):
        start = 0 if refs[0] in ids else -1
        seq = refs if start == 0 else refs[::-1]
        out, left = [seq[0]], STUB_M
        for n in seq[1:]:
            d = dist(nodes[out[-1]], nodes[n])
            f = min(1.0, left / d) if d else 1.0
            a, b = nodes[out[-1]], nodes[n]
            new = new_node(nodes, a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            out.append(new)
            left -= d * f
            if left <= 1:
                break
        stubs[sid] = (t, out if start == 0 else out[::-1])


def write_osm(path, nodes, ways, rels):
    used = {n for _, r in ways.values() for n in r}
    root = ET.Element("osm", version="0.6")
    for n in sorted(used):
        ET.SubElement(root, "node", id=n, lat=f"{nodes[n][0]:.7f}", lon=f"{nodes[n][1]:.7f}",
                      version="1")
    for k, (i, (t, refs)) in enumerate(ways.items()):
        w = ET.SubElement(root, "way", id=i, version="1")
        for n in refs:
            ET.SubElement(w, "nd", ref=n)
        for a, b in t.items():
            if a in ("highway", "name", "oneway", "lanes", "railway", "lanes:forward",
                     "lanes:backward", "junction", "turn:lanes"):
                ET.SubElement(w, "tag", k=a, v=b)
    for r in rels:
        m = [x.get("ref") for x in r.iter("member")]
        if all(x in ways or x in used for x in m):
            root.append(r)
    ET.ElementTree(root).write(path)


def run(*cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(p.stderr[-3000:])
    return p.stderr


def clean_header(path):
    """Drop netconvert's header comment (time stamp, temporary paths): same input, same file."""
    text = gzip.open(path, "rt", encoding="utf-8").read()
    a, b = text.index("<!--"), text.index("-->") + 3
    text = text[:a] + "<!-- PROVISIONAL. Built by rl/multi/build_net.py -->" + text[b:]
    with open(path, "wb") as f, gzip.GzipFile("", "wb", 9, f, 0) as z:
        z.write(text.encode("utf-8"))


def lane_links(n_from, moves):
    """Lane connections of one approach. moves: [(target edge, direction, lanes of the target)].

    Right turns use lane 0, left and U-turns the left lane, straight traffic every lane. Where the
    road gets wider, the new lane is on the right; where three lanes become two, the right lane
    leaves if there is a right turn (slip lane), otherwise the left lane merges. Where two lanes
    become one, the left lane has to merge.
    """
    links = []
    for to, d, n_to in moves:
        if d in "rR":
            links.append((0, to, 0))
        elif d in "lLt":
            links += [(n_from - 1, to, k) for k in range(n_to)]
        else:
            right = any(q in "rR" for _, q, _ in moves)
            drop = n_from - n_to if n_from > n_to > 1 and right else 0
            gain = max(0, n_to - n_from)
            links += [(0, to, k) for k in range(gain)]
            links += [(k + drop, to, k + gain) for k in range(min(n_from, n_to))]
            if n_from > n_to > 1 and not right:          # no slip lane: the left lanes merge
                links += [(k, to, n_to - 1) for k in range(n_to, n_from)]
    return links


def set_lanes(net, prefix, want, drop_turn, links=()):
    """Write the lane counts {edge id: n} into the plain files; no movement is added or lost."""
    edg = ET.parse(f"{prefix}.edg.xml")
    edges = {e.get("id"): e for e in edg.getroot().findall("edge")}
    if set(want) - set(edges):
        raise SystemExit(f"config lanes: unknown edges {sorted(set(want) - set(edges))}")
    changed = {}
    for i, n in want.items():
        old = int(edges[i].get("numLanes"))
        if old != n:
            changed[i] = [old, n]
            edges[i].set("numLanes", str(n))
            for ln in edges[i].findall("lane"):
                edges[i].remove(ln)
    edg.write(f"{prefix}.edg.xml")
    moves = collections.defaultdict(dict)                 # from edge -> {to edge: direction}
    for c in net.findall("connection"):
        if not c.get("from").startswith(":"):
            moves[c.get("from")][c.get("to")] = c.get("dir")
    con = ET.parse(f"{prefix}.con.xml")
    root = con.getroot()
    redo = {f for f, m in moves.items() if f in changed or set(m) & set(changed)}
    for c in list(root.findall("connection")):
        if c.get("from") in redo or (c.get("from"), c.get("to")) in drop_turn:
            root.remove(c)
    for f in sorted(redo):
        for a, to, b in lane_links(int(edges[f].get("numLanes")), [
                (t, d, int(edges[t].get("numLanes"))) for t, d in moves[f].items()
                if (f, t) not in drop_turn]):
            ET.SubElement(root, "connection", {"from": f, "to": to, "fromLane": str(a),
                                               "toLane": str(b)})
    for x in links:                                      # merges written out lane by lane
        old = [c for c in root.findall("connection")
               if (c.get("from"), c.get("to")) == (x["from"], x["to"])]
        if not old:
            raise SystemExit(f"config links: no connection {x['from']} -> {x['to']}")
        for c in old:
            root.remove(c)
        for a, b in x["lanes"]:
            ET.SubElement(root, "connection", {"from": x["from"], "to": x["to"],
                                               "fromLane": str(a), "toLane": str(b)})
    con.write(f"{prefix}.con.xml")
    return changed


def main():
    cfg_path = Path(sys.argv[1]).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out = cfg_path.parent
    nodes, ways, rels = load_osm(REPO / cfg["osm"])
    for c in cfg.get("closed", []):        # part of a way that cars cannot use (source in config)
        t, refs = ways.pop(c["way"])
        a, b = sorted(refs.index(n) for n in c["between"])
        ways[c["way"]], ways[c["way"] + "1"] = (t, refs[:a + 1]), (t, refs[b:])
    mains, stubs = select(cfg, nodes, ways)
    on_main = {n for t, r in mains.values() for n in r}
    cut_ends(nodes, stubs, on_main)
    # stub ids must be numeric for netconvert: 90000000 + k, mapping kept in the report
    stub_map = {str(90000000 + k): s for k, s in enumerate(sorted(stubs))}
    allw = {**mains, **{k: stubs[s] for k, s in stub_map.items()}}
    nc = sumo_home() / "bin" / "netconvert"
    nc = nc if nc.exists() else "netconvert"          # framework install: binary on the PATH
    typ = sumo_home() / "data" / "typemap" / "osmNetconvert.typ.xml"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        write_osm(tmp / "sel.osm.xml", nodes, allw, rels)
        log = run(nc, "--osm-files", tmp / "sel.osm.xml", "--type-files", typ, "--ramps.guess",
                  "false", "--tls.guess", "false", "--tls.guess-signals", "false",
                  "--geometry.remove", "true", "--geometry.remove.keep-edges.explicit", "",
                  "--junctions.join", "false", "--output.street-names", "true",
                  "--plain-output-prefix", tmp / "p", "-o", tmp / "raw.net.xml")
        # node patch: joined signalised junctions; every other node keeps give-way rules
        nod = ET.Element("nodes")
        loc = ET.parse(tmp / "p.nod.xml").getroot()
        xy = {n.get("id"): (float(n.get("x")), float(n.get("y"))) for n in loc.findall("node")}
        for j in cfg["junctions"]:
            ET.SubElement(nod, "join", id=j["id"], nodes=" ".join(j["osm_nodes"]),
                          type="traffic_light")
            if "shape_m" in j:          # stop lines, metres from the mean of the joined nodes
                c = [xy[n] for n in j["osm_nodes"]]
                cx, cy = (sum(v[k] for v in c) / len(c) for k in (0, 1))
                j["_shape"] = " ".join(f"{cx + a:.2f},{cy + b:.2f}" for a, b in j["shape_m"])
                nod[-1].set("x", f"{cx:.2f}")
                nod[-1].set("y", f"{cy:.2f}")
                nod[-1].set("shape", j["_shape"])
        for g in cfg.get("joins", []):
            ET.SubElement(nod, "join", id=g["id"], nodes=" ".join(g["osm_nodes"]),
                          type="priority")
        for n, pts in cfg.get("node_shape_m", {}).items():     # short merge / diverge areas
            x, y = xy[n]
            ET.SubElement(nod, "node", id=n, x=str(x), y=str(y),
                          shape=" ".join(f"{x + a:.2f},{y + b:.2f}" for a, b in pts))
        ET.ElementTree(nod).write(tmp / "patch.nod.xml")
        # speed limits by road class (source in the config)
        edg = ET.parse(tmp / "p.edg.xml")
        tram = 0
        for e in edg.getroot().findall("edge"):
            kind = e.get("type", "")
            v = cfg["speed"]["tram_ms"] if "tram" in kind else cfg["speed"]["car_ms"]
            tram += "tram" in kind
            e.set("speed", f"{v:.2f}")
            for ln in e.findall("lane"):
                ln.attrib.pop("speed", None)
        edg.write(tmp / "p.edg.xml")
        log += run(nc, "-n", f"{tmp/'p.nod.xml'},{tmp/'patch.nod.xml'}", "-e", tmp / "p.edg.xml",
                   "-x", tmp / "p.con.xml", "-t", tmp / "p.typ.xml", "--no-turnarounds", "true",
                   "--no-turnarounds.tls", "true", "--tls.default-type", "static",
                   "--junctions.join", "false", "--output.street-names", "true",
                   "--default.spreadtype", "right", "-o", tmp / "n.net.xml")
        # lane counts (sources in the config) and U-turns at the signalised junctions: only those
        # listed in the config stay
        net = ET.parse(tmp / "n.net.xml").getroot()
        ids = {j["id"] for j in cfg["junctions"]}
        keep = cfg.get("uturns", {}).get("from_edges", [])
        drop = {(c.get("from"), c.get("to")) for c in net.findall("connection")
                if c.get("dir") == "t" and c.get("tl") in ids and c.get("from") not in keep}
        banned = {tuple(b["turn"]) for b in cfg.get("banned_turns", [])}
        unknown = banned - {(c.get("from"), c.get("to")) for c in net.findall("connection")}
        if unknown:
            raise SystemExit(f"config banned_turns: unknown turns {sorted(unknown)}")
        drop |= banned
        want = {e: g["value"] for g in cfg.get("lanes", []) for e in g["edges"]}
        log += run(nc, "-s", tmp / "n.net.xml", "--plain-output-prefix", tmp / "q", "-o",
                   tmp / "q.net.xml", "--offset.disable-normalization", "true",
                   "--no-turnarounds", "true", "--no-turnarounds.tls", "true")
        if cfg.get("zipper"):                       # merges where the cars take turns
            nod = ET.parse(tmp / "q.nod.xml")
            by_id = {n.get("id"): n for n in nod.getroot().findall("node")}
            for n in cfg["zipper"]["nodes"]:
                by_id[n].set("type", "zipper")
            nod.write(tmp / "q.nod.xml")
        changed = set_lanes(net, tmp / "q", want, drop, cfg.get("links", []))
        log += run(nc, "-n", tmp / "q.nod.xml", "-e", tmp / "q.edg.xml", "-x", tmp / "q.con.xml",
                   "-t", tmp / "q.typ.xml", "--no-turnarounds", "true", "--no-turnarounds.tls",
                   "true", "--junctions.join", "false", "--tls.default-type", "static",
                   "--offset.disable-normalization", "true", "--output.street-names", "true",
                   "-o", out / "net.net.xml.gz")
        clean_header(out / "net.net.xml.gz")
    lanes_missing = sorted({t.get("name", i) for i, (t, r) in mains.items()
                            if "highway" in t and "lanes" not in t
                            and not any(e.lstrip("-").split("#")[0] == i for e in want)})
    report = {"status": "PROVISIONAL", "osm": cfg["osm"],
              "ways_kept": len(mains), "stubs": {k: s.split("_")[0] for k, s in stub_map.items()},
              "lane_count_is_type_default": lanes_missing, "lanes_changed": changed,
              "netconvert_warnings": [x for x in log.splitlines() if x.startswith("Warning")]}
    (out / "net_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "stubs"}, indent=1,
                     ensure_ascii=False), len(stub_map), "stubs")


if __name__ == "__main__":
    main()

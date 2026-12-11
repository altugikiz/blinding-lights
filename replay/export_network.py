"""
export_network.py (branch replay-export) — export the static v2s network geometry once, shared by
all replays. Read-only: reads sumo/v2s/osm.net.xml.gz via sumolib; writes
replay/network/{network.json, tls_links.json, phases.json}. No model/result/network change.

Contract v1.0 — see replay/CONTRACT.md and replay/schema/.
"""
from __future__ import annotations
import os, sys, json, gzip, hashlib, re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/"rl"))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import sumolib
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from ambulance_rule import YELLOW_AFTER

NET = REPO/"sumo"/"v2s"/"osm.net.xml.gz"
OUTD = REPO/"replay"/"network"; OUTD.mkdir(parents=True, exist_ok=True)
CONTRACT_VERSION = "1.0"
PHASE_NAMES = {0: "Meltem through", 1: "Tram + right turns", 2: "Baha Sürelsan through"}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def net_location():
    with gzip.open(NET, "rt", encoding="utf-8") as f:
        head = f.read(6000)
    out = {}
    for k in ("netOffset", "convBoundary", "origBoundary", "projParameter"):
        m = re.search(k + r'="([^"]*)"', head)
        out[k] = m.group(1) if m else None
    return out


def main():
    loc = net_location()
    netOffset = [float(v) for v in loc["netOffset"].split(",")]
    convB = [float(v) for v in loc["convBoundary"].split(",")]
    origin = [convB[0], convB[1]]
    unity_mapping = ("unity_x = sumo_x - origin_x; unity_z = sumo_y - origin_y; unity_y = 0 "
                     "(origin = convBoundary xmin,ymin). SUMO x=east, y=north, metres. "
                     "angle_deg: 0=north, clockwise.")
    net = sumolib.net.readNet(str(NET), withInternal=True)

    # ── lanes ──
    lanes = []
    tram_tracks = []
    for e in net.getEdges(withInternal=True):
        eid = e.getID()
        is_internal = eid.startswith(":")
        for lane in e.getLanes():
            allow = [c for c in ("passenger", "tram", "emergency", "bus", "truck",
                                 "bicycle", "pedestrian", "rail", "delivery", "taxi")
                     if lane.allows(c)]
            shape = [[round(x, 2), round(y, 2)] for x, y in lane.getShape()]
            lanes.append({
                "id": lane.getID(), "edge_id": eid, "index": lane.getIndex(),
                "allow": allow, "speed_limit_ms": round(lane.getSpeed(), 4),
                "width_m": round(lane.getWidth(), 3), "length_m": round(lane.getLength(), 3),
                "shape": shape, "is_internal": is_internal,
            })
            if lane.allows("tram"):
                tram_tracks.append(lane.getID())

    # ── junctions ──
    junctions = []
    for node in net.getNodes():
        shp = [[round(x, 2), round(y, 2)] for x, y in node.getShape()] if node.getShape() else []
        c = node.getCoord()
        junctions.append({"id": node.getID(), "type": node.getType(),
                          "x": round(c[0], 2), "y": round(c[1], 2), "shape": shp})

    # ── TLS controlled links (index -> in/out/via/dir/stopline) ──
    tls = net.getTLS(TARGET_TLS)
    link_rows = {}
    for e in net.getEdges(withInternal=False):
        for lane in e.getLanes():
            for c in lane.getOutgoing():
                if c.getTLSID() == TARGET_TLS and c.getTLLinkIndex() is not None and c.getTLLinkIndex() >= 0:
                    li = c.getTLLinkIndex()
                    stop = lane.getShape()[-1]  # downstream end of the incoming lane
                    link_rows[li] = {
                        "index": li, "incoming_lane": lane.getID(),
                        "outgoing_lane": c.getToLane().getID(),
                        "via_lane": c.getViaLaneID() or None,
                        "direction": c.getDirection(),
                        "stop_line": [round(stop[0], 2), round(stop[1], 2)],
                    }
    links = [link_rows[i] for i in sorted(link_rows)]
    state_len = len(GREEN_PHASE_STATES[0])
    assert len(links) == state_len, f"link count {len(links)} != state len {state_len}"

    # stop_lines (per controlled incoming lane, unique)
    seen = set(); stop_lines = []
    for l in links:
        if l["incoming_lane"] not in seen:
            seen.add(l["incoming_lane"])
            stop_lines.append({"lane_id": l["incoming_lane"], "x": l["stop_line"][0], "y": l["stop_line"][1]})

    # ── write network.json ──
    network = {
        "contract_version": CONTRACT_VERSION,
        "net_file": "sumo/v2s/osm.net.xml.gz", "net_sha256": sha256(NET),
        "coordinate_system": {"netOffset": netOffset, "convBoundary": convB,
                              "projParameter": loc["projParameter"], "origin": origin,
                              "unity_mapping": unity_mapping},
        "lanes": lanes, "junctions": junctions,
        "tram_tracks": sorted(set(tram_tracks)), "stop_lines": stop_lines,
    }
    (OUTD/"network.json").write_text(json.dumps(network, indent=1), encoding="utf-8", newline="\n")

    tls_links = {
        "contract_version": CONTRACT_VERSION, "tls_id": TARGET_TLS,
        "n_links": len(links), "state_string_length": state_len,
        "direction_legend": {"s": "straight", "l": "left", "r": "right", "t": "turn-around (U-turn)",
                             "L": "partially-left", "R": "partially-right", "invalid": "no direction"},
        "links": links,
    }
    (OUTD/"tls_links.json").write_text(json.dumps(tls_links, indent=1), encoding="utf-8", newline="\n")

    phases = {
        "contract_version": CONTRACT_VERSION,
        "state_char_legend": {"G": "protected green", "g": "permissive green",
                              "y": "yellow", "r": "red"},
        "green_phases": {str(k): {"state": v, "name": PHASE_NAMES[k]} for k, v in GREEN_PHASE_STATES.items()},
        "yellow_after": {str(k): v for k, v in YELLOW_AFTER.items()},
        "all_red": "r" * state_len,
    }
    (OUTD/"phases.json").write_text(json.dumps(phases, indent=1), encoding="utf-8", newline="\n")

    print(f"network.json: {len(lanes)} lanes ({sum(1 for l in lanes if l['is_internal'])} internal), "
          f"{len(junctions)} junctions, {len(tram_tracks)} tram lanes, {len(stop_lines)} stop lines")
    print(f"tls_links.json: {len(links)} links (state length {state_len})")
    print(f"phases.json: {len(GREEN_PHASE_STATES)} green phases + yellow_after + all_red")
    print(f"net_sha256 {network['net_sha256']}")


if __name__ == "__main__":
    main()

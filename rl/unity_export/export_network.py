"""
Export the road network around the target junction for the Unity visualisation.

Writes a JSON file with:
  - every lane (normal + junction-internal) that has a shape point within --radius
    of the target junction: id, edge, shape [[x, y], ...], width, allowed vClasses
  - junction polygons in the same area
  - the 21 signal links of TARGET_TLS: from lane, to lane, internal "via" lane
    (the path a turning vehicle follows inside the junction) and direction

Coordinates are raw SUMO metres (x east, y north). Unity maps (x, y) -> (x, z)
after subtracting the junction centre stored in "origin".

Usage (from blinding-lights/, venv active):
    python rl/unity_export/export_network.py --out ../blinding-lights-unity/Assets/Replays/network.json
"""

import argparse
import json
import math
import sys
from pathlib import Path

import sumolib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dqn_shared import NET_FILE, TARGET_TLS  # noqa: E402

DEFAULT_RADIUS_M = 250.0
COORD_DECIMALS = 2


def _round_shape(shape):
    return [[round(x, COORD_DECIMALS), round(y, COORD_DECIMALS)] for x, y in shape]


def _near(shape, cx, cy, radius):
    return any(math.hypot(x - cx, y - cy) <= radius for x, y in shape)


def _lane_record(lane):
    edge = lane.getEdge()
    return {
        "id": lane.getID(),
        "edge": edge.getID(),
        "internal": edge.getFunction() == "internal",
        "width": round(lane.getWidth(), COORD_DECIMALS),
        "allow": sorted(lane.getPermissions()),
        "shape": _round_shape(lane.getShape()),
    }


def _signal_links(net, tls_id):
    tls = net.getTLS(tls_id)
    links = []
    for in_lane, out_lane, index in sorted(tls.getConnections(), key=lambda c: c[2]):
        conn = next(c for c in in_lane.getOutgoing() if c.getToLane() == out_lane)
        links.append({
            "index": index,
            "from": in_lane.getID(),
            "to": out_lane.getID(),
            "via": conn.getViaLaneID() or None,
            "dir": conn.getDirection(),   # s=straight l=left r=right t=u-turn
        })
    return links


def export(radius: float) -> dict:
    net = sumolib.net.readNet(str(NET_FILE), withInternal=True)
    cx, cy = net.getNode(TARGET_TLS).getCoord()

    lanes = [
        _lane_record(lane)
        for edge in net.getEdges(withInternal=True)
        for lane in edge.getLanes()
        if _near(lane.getShape(), cx, cy, radius)
    ]
    junctions = [
        {"id": node.getID(), "shape": _round_shape(node.getShape())}
        for node in net.getNodes()
        if node.getShape() and _near(node.getShape(), cx, cy, radius)
    ]
    return {
        "source": NET_FILE.name,
        "tls_id": TARGET_TLS,
        "origin": [round(cx, COORD_DECIMALS), round(cy, COORD_DECIMALS)],
        "radius_m": radius,
        "lanes": lanes,
        "junctions": junctions,
        "signal_links": _signal_links(net, TARGET_TLS),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--radius", type=float, default=DEFAULT_RADIUS_M,
                        help="metres around the junction to export")
    args = parser.parse_args()

    data = export(args.radius)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, separators=(",", ":")))

    n_internal = sum(lane["internal"] for lane in data["lanes"])
    print(f"lanes: {len(data['lanes'])} ({n_internal} internal) | "
          f"junctions: {len(data['junctions'])} | "
          f"signal links: {len(data['signal_links'])} | "
          f"{args.out.stat().st_size / 1024:.0f} KB -> {args.out}")


if __name__ == "__main__":
    main()

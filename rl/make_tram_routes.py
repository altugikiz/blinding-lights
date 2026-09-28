"""
make_tram_routes.py — Generate SUMO T3 tram route files from the verified timetable.

Usage:
    python make_tram_routes.py [options]

Required (unless --provisional-length is given):
    All run_time_parameters in tram_t3_timetable.yaml must be non-null.

Options:
    --sim-start HH:MM     Real clock time corresponding to SUMO t=0  [08:00]
    --sim-end   HH:MM     Real clock time corresponding to sim end    [09:00]
    --out-file  PATH      Output SUMO route XML file
    --provisional-length  Allow null run_time_parameters using provisional values.
                          Output file is stamped PROVISIONAL and must not be used
                          for any performance evaluation.
    --print-arrivals      Print junction arrival times for --sim-start window ±2 min
                          offset and exit without writing a route file.

Logic:
    For each tram departure from the timetable:
      1. Compute timetable_meltem_arrival = departure + run_time_*_to_meltem_min
      2. Compute junction_arrival:
           T3:0: junction_arrival = timetable_meltem_arrival + dwell_meltem_s
                                    + meltem_stop_to_junction_m / tram_speed
           T3:1: junction_arrival = timetable_meltem_arrival - approach_lane_length_m / tram_speed
                 (T3:1 crosses junction BEFORE Meltem stop)
      3. Compute SUMO departure time = junction_arrival - sumo_travel_junction_to_start
         where sumo_travel_junction_to_start is taken from sumo_ref_T3_0_start_to_meltem_until_s
         plus the post-stop leg for T3:0, or analogous for T3:1.
    Only departures whose junction crossing falls within [sumo_t_start, sumo_t_end] are included.
"""

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).parent.parent
TIMETABLE_FILE = REPO_ROOT / "sumo" / "tram_t3_timetable.yaml"
DEFAULT_OUT    = REPO_ROOT / "sumo" / "tram_t3_routes.rou.xml"

MELTEM_TO_JCT_M  = 186.59   # T3:0: verified from sumolib (approach lane geometry)
T3_1_APPROACH_M  = 169.69   # T3:1: approach lane length (junction is at end of 963340891#3_0)
DEFAULT_SPEED_MS = 70 / 3.6  # 70 km/h = 19.44 m/s


def hhmm_to_seconds(s: str) -> int:
    """Convert HH:MM to seconds since midnight."""
    h, m = s.split(":")
    return int(h) * 3600 + int(m) * 60


def seconds_to_hhmm(s: float) -> str:
    s = int(s)
    return f"{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}"


def load_timetable():
    with open(TIMETABLE_FILE) as f:
        return yaml.safe_load(f)


def check_required_params(tt, provisional: bool) -> dict:
    p = tt["run_time_parameters"]
    prov = tt["provisional_parameters"]
    fields = [
        "run_time_muze_to_meltem_min",
        "run_time_varsak_to_meltem_min",
        "dwell_time_meltem_s",
        "tram_length_m",
    ]
    missing = [f for f in fields if p[f] is None]
    if missing and not provisional:
        print("ERROR: the following parameters are null in tram_t3_timetable.yaml:")
        for f in missing:
            print(f"  {f}")
        print("\nThese MUST be verified before generating a final route file.")
        print("Use --provisional-length to generate a PROVISIONAL file for pipeline testing only.")
        sys.exit(1)

    resolved = {}
    for f in fields:
        resolved[f] = p[f] if p[f] is not None else prov[f.replace("run_time_muze_to_meltem_min", "provisional_run_time_muze_to_meltem_min").replace("run_time_varsak_to_meltem_min", "provisional_run_time_varsak_to_meltem_min").replace("dwell_time_meltem_s", "provisional_dwell_time_meltem_s").replace("tram_length_m", "provisional_tram_length_m")]
    return resolved


def compute_junction_arrivals(tt, params, sim_start_s, sim_end_s):
    """Return list of (direction, departure_hhmm, jct_arrival_s, sumo_depart_s)."""
    speed = DEFAULT_SPEED_MS
    rt0 = params["run_time_muze_to_meltem_min"] * 60   # T3:0 run time Müze→Meltem (s)
    rt1 = params["run_time_varsak_to_meltem_min"] * 60  # T3:1 run time Varsak→Meltem (s)
    dwell = params["dwell_time_meltem_s"]
    sumo_ref_t30 = tt["run_time_parameters"]["sumo_ref_T3_0_start_to_meltem_until_s"]
    if sumo_ref_t30 is None:
        sumo_ref_t30 = rt0  # fallback

    arrivals = []

    for dep_hhmm in tt["timetable"]["T3_0_departures_from_muze"]:
        dep_s = hhmm_to_seconds(dep_hhmm)
        meltem_arrival_s = dep_s + rt0
        # T3:0: stop at Meltem (before junction), then travel to junction
        post_stop_s = dwell + MELTEM_TO_JCT_M / speed
        jct_arrival_s = meltem_arrival_s + post_stop_s
        # SUMO departure: such that the tram crosses junction at jct_arrival_s (real time)
        # sumo_t=0 corresponds to sim_start_s (real seconds since midnight)
        jct_sumo_s = jct_arrival_s - sim_start_s
        # Pre-junction travel time within SUMO route = sumo_ref_T3_0_start_to_meltem + post_stop_s
        sumo_pre_jct = sumo_ref_t30 + dwell + MELTEM_TO_JCT_M / speed
        sumo_depart = jct_sumo_s - sumo_pre_jct
        arrivals.append(("T3:0", dep_hhmm, jct_arrival_s - sim_start_s, sumo_depart))

    for dep_hhmm in tt["timetable"]["T3_1_departures_from_varsak"]:
        dep_s = hhmm_to_seconds(dep_hhmm)
        meltem_arrival_s = dep_s + rt1
        # T3:1: Meltem stop is AFTER the junction.
        # The tram must cross the junction at (meltem_arrival_s - approach_travel_s)
        # where approach_travel_s = approach_lane_length / speed
        approach_s = T3_1_APPROACH_M / speed
        jct_arrival_s = meltem_arrival_s - approach_s
        jct_sumo_s = jct_arrival_s - sim_start_s
        # For T3:1: no verified SUMO reference time, use run_time as proxy
        sumo_pre_jct = rt1 - approach_s
        if sumo_pre_jct <= 0:
            sumo_pre_jct = rt1
        sumo_depart = jct_sumo_s - sumo_pre_jct
        arrivals.append(("T3:1", dep_hhmm, jct_arrival_s - sim_start_s, sumo_depart))

    # Filter to simulation window
    margin = 60  # include trams that enter route slightly before sim start
    filtered = [
        a for a in arrivals
        if -margin <= a[3] and a[2] <= (sim_end_s - sim_start_s)
    ]
    return filtered


def print_arrivals(tt, params, sim_start_s, sim_end_s, offsets_min=(-2, -1, 0, 1, 2)):
    print(f"\nJunction arrival times — simulation window "
          f"{seconds_to_hhmm(sim_start_s)} – {seconds_to_hhmm(sim_end_s)}")
    print(f"(run_time offsets: {offsets_min} min)\n")

    base_arrivals = compute_junction_arrivals(tt, params, sim_start_s, sim_end_s)

    print(f"{'Dir':<6} {'Dep':<8} {'Offset':>8}  {'Junction (real)':>15}  "
          f"{'SUMO t (s)':>12}  {'Gap to opposite (s)':>20}")
    print("-" * 76)

    for offset_min in offsets_min:
        p_off = dict(params)
        p_off["run_time_muze_to_meltem_min"]    += offset_min
        p_off["run_time_varsak_to_meltem_min"]  += offset_min
        arrivals = compute_junction_arrivals(tt, p_off, sim_start_s, sim_end_s)
        print(f"\n  Offset {offset_min:+d} min:")
        prev_by_dir = {"T3:0": None, "T3:1": None}
        for direction, dep_hhmm, jct_sumo_s, _ in sorted(arrivals, key=lambda x: x[2]):
            jct_real = jct_sumo_s + sim_start_s
            opp = "T3:1" if direction == "T3:0" else "T3:0"
            gap = "--"
            if prev_by_dir[opp] is not None:
                gap = f"{abs(jct_sumo_s - prev_by_dir[opp]):+.0f}s"
            prev_by_dir[direction] = jct_sumo_s
            print(f"  {direction:<6} {dep_hhmm:<8} {offset_min:>+8}  "
                  f"{seconds_to_hhmm(jct_real):>15}  {jct_sumo_s:>12.0f}s  {gap:>20}")


def write_route_xml(arrivals, params, out_path, provisional: bool):
    stamp = "PROVISIONAL — run_time parameters are nominal, not verified" if provisional else "verified"
    tram_len = params["tram_length_m"]

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<!-- T3 tram route file  |  status: {stamp} -->',
        f'<!-- tram_length_m={tram_len}  |  generated by rl/make_tram_routes.py -->',
        '<routes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/routes_file.xsd">',
        f'  <vType id="pt_tram_custom" vClass="tram" length="{tram_len}" maxSpeed="19.44"',
        f'         accel="1.0" decel="3.0" guiShape="rail/tram"/>',
    ]

    # Route edges are taken from osm_pt.rou.xml (verified)
    t3_0_edges = (
        "963340892#0 963340892#1 963340892#2 963340892#3 963340892#4 963340892#5 "
        "963340892#6 963340892#7 963340892#8 963340892#9 963340892#10 963340892#11 "
        "963340892#14 963340892#15 963340892#16 963340892#17"
    )
    t3_1_edges = (
        "963340891#0 963340891#1 963340891#2 963340891#3 963340891#6 963340891#7 "
        "963340891#8 963340891#9 963340891#10 963340891#11 963340891#12 963340891#13 "
        "963340891#14 963340891#15 963340891#16 963340891#17 963340891#18"
    )

    lines.append(f'  <route id="route_T3_0" edges="{t3_0_edges}"/>')
    lines.append(f'  <route id="route_T3_1" edges="{t3_1_edges}"/>')
    lines.append("")

    for i, (direction, dep_hhmm, _jct_sumo, sumo_depart) in enumerate(
        sorted(arrivals, key=lambda x: x[3])
    ):
        if sumo_depart < 0:
            continue  # skip trams that would depart before simulation start
        route_id = "route_T3_0" if direction == "T3:0" else "route_T3_1"
        vid = f"tram_{direction.replace(':','_')}_{i:03d}"
        lines.append(
            f'  <vehicle id="{vid}" type="pt_tram_custom" route="{route_id}" '
            f'depart="{sumo_depart:.1f}" departLane="0" departSpeed="0"/>'
        )

    lines.append("</routes>")

    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nWrote {len([a for a in arrivals if a[3] >= 0])} vehicle entries → {out_path}")
    if provisional:
        print("  *** FILE IS PROVISIONAL — do not use for performance evaluation ***")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim-start", default="08:00")
    parser.add_argument("--sim-end",   default="09:00")
    parser.add_argument("--out-file",  default=str(DEFAULT_OUT))
    parser.add_argument("--provisional-length", action="store_true")
    parser.add_argument("--print-arrivals", action="store_true")
    args = parser.parse_args()

    tt = load_timetable()
    params = check_required_params(tt, args.provisional_length)

    sim_start_s = hhmm_to_seconds(args.sim_start)
    sim_end_s   = hhmm_to_seconds(args.sim_end)

    if args.print_arrivals:
        print_arrivals(tt, params, sim_start_s, sim_end_s)
        return

    arrivals = compute_junction_arrivals(tt, params, sim_start_s, sim_end_s)
    write_route_xml(arrivals, params, args.out_file, args.provisional_length)


if __name__ == "__main__":
    main()

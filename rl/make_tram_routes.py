"""
make_tram_routes.py — Generate LOCAL T3 tram route files for the target junction.

Each tram is inserted just after the preceding stop and removed just after the next stop.
Only the junction-local segment is simulated; the rest of the T3 line is excluded
(C5 showed 92% of tram wait came from other signals, not the target junction).

Insertion logic:
  T3:0 (Müze→Varsak, westbound):
    - Meltem stop is BEFORE the junction.
    - Timetable gives the DEPARTURE time from Meltem (T3_0_meltem_departures_weekday).
    - SUMO vehicle is inserted at the start of edge 963340892#11 such that it arrives at
      the Meltem stop position at (departure_time - dwell_meltem_s), i.e. it departs
      Meltem at the timetable time.
    - Route: 963340892#11  963340892#14  963340892#16  963340892#17
      (from just before Meltem stop through junction to just after next stop)

  T3:1 (Varsak→Müze, eastbound):
    - Meltem stop is AFTER the junction.
    - Timetable gives the ARRIVAL time at Meltem (T3_1_meltem_arrivals_weekday).
    - SUMO vehicle is inserted at the start of edge 963340891#3 such that it arrives at
      the Meltem stop position (on 963340891#6) at the timetable time.
    - Route: 963340891#3  963340891#6  963340891#8  963340891#9
      (from just before junction through Meltem stop to just after)

Travel-time computation (SUMO kinematics):
  Assumes constant max_speed_ms and ignores acceleration phases (conservative).
  If tram_length_m or dwell_meltem_s is null, the script refuses unless
  --provisional is given, and stamps the output PROVISIONAL.

Usage:
    python rl/make_tram_routes.py [--provisional] [--sim-start HH:MM] [--sim-end HH:MM]
                                   [--out-file PATH]

Data source:
    sumo/tram_t3_timetable.yaml  (must have TSV source files present for non-PROVISIONAL run)
"""

import argparse
import sys
import csv
from datetime import datetime
from pathlib import Path

import yaml

REPO_ROOT      = Path(__file__).parent.parent
TIMETABLE_FILE = REPO_ROOT / "sumo" / "tram_t3_timetable.yaml"
DEFAULT_OUT    = REPO_ROOT / "sumo" / "tram_t3_routes.rou.xml"

# ── geometry (from sumolib, verified) ──────────────────────────────────────────
# T3:0: start of 963340892#11 to Meltem stop startPos
T3_0_ENTRY_TO_MELTEM_M = 329.50     # stop startPos on approach lane
# T3:1: start of 963340891#3 to Meltem stop startPos on 963340891#6
#   = approach lane length (169.69) + position on departure lane (186.24)
T3_1_ENTRY_TO_MELTEM_M = 169.69 + 186.24   # = 355.93 m

# ── routes (local segment only) ────────────────────────────────────────────────
T3_0_ROUTE = "963340892#11 963340892#14 963340892#16 963340892#17"
T3_1_ROUTE = "963340891#3 963340891#6 963340891#8 963340891#9"

PROVISIONAL_PARAMS = {
    "tram_length_m": 30.0,     # nominal — typical single-car tram; NOT verified for T3 Antalya
    "dwell_meltem_s": 20.0,    # nominal
}


def hhmm_to_s(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 3600 + int(m) * 60


def s_to_hhmmss(s: float) -> str:
    s = int(s)
    return f"{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}"


def load_timetable():
    with open(TIMETABLE_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _normalise_header(h: str) -> str:
    """Normalise a TSV column header for case- and accent-insensitive matching."""
    return (h.strip()
             .upper()
             .replace("Ü", "U")
             .replace("Ö", "O")
             .replace("Ş", "S")
             .replace("Ğ", "G")
             .replace("İ", "I")
             .replace("Ç", "C"))


def _find_column(headers: list[str], target: str) -> str | None:
    """Return the raw header name that matches target after normalisation, or None."""
    norm_target = _normalise_header(target)
    for h in headers:
        if _normalise_header(h) == norm_target:
            return h
    return None


def load_tsv_meltem_times(tsv_path: Path) -> list[str]:
    """
    Return list of HH:MM strings from the MELTEM column of an ANTALYAKART TSV.

    Column matching is done by header name (case- and Turkish-accent-insensitive):
    MELTEM / MÜZE / VARSAK etc. are all recognised regardless of encoding variant.
    Times are returned as HH:MM (seconds component stripped if present).
    """
    times = []
    with open(tsv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        headers = reader.fieldnames or []
        meltem_col = _find_column(headers, "MELTEM")
        if meltem_col is None:
            raise ValueError(
                f"No MELTEM column found in {tsv_path}. "
                f"Available headers: {headers}"
            )
        for row in reader:
            raw = row[meltem_col].strip()
            if not raw:
                continue
            # Accept HH:MM or HH:MM:SS
            parts = raw.split(":")
            hh, mm = parts[0], parts[1]
            times.append(f"{int(hh):02d}:{int(mm):02d}")
    return times


def resolve_params(tt: dict, provisional: bool) -> tuple[dict, bool]:
    """Return (params_dict, is_provisional)."""
    p = tt.get("parameters", {})
    _tl = p.get("tram_length_m")
    tram_len = _tl["value"] if isinstance(_tl, dict) else _tl
    dwell    = p.get("dwell_meltem_s")
    speed    = p.get("max_speed_ms", 19.44)

    missing = []
    if tram_len is None:
        missing.append("tram_length_m")
    if dwell is None:
        missing.append("dwell_meltem_s")

    if missing and not provisional:
        print("ERROR: the following parameters are null in tram_t3_timetable.yaml:")
        for f in missing:
            print(f"  {f}")
        print("\nUse --provisional to generate a PROVISIONAL file for pipeline testing.")
        sys.exit(1)

    resolved = {
        "tram_length_m": tram_len if tram_len is not None else PROVISIONAL_PARAMS["tram_length_m"],
        "dwell_meltem_s": dwell if dwell is not None else PROVISIONAL_PARAMS["dwell_meltem_s"],
        "max_speed_ms": speed,
    }
    is_prov = bool(missing)
    return resolved, is_prov


def resolve_timetable(tt: dict, provisional: bool) -> tuple[list[str], list[str], bool]:
    """
    Return (t3_0_meltem_departures, t3_1_meltem_arrivals, is_provisional).
    Tries to load from TSV source files first; falls back to yaml inline lists;
    if both are absent and provisional=True, uses empty lists and stamps PROVISIONAL.
    """
    meta = tt.get("metadata", {})
    tbl  = tt.get("timetable", {})
    is_prov = False

    # T3:1 Varsak→Müze Meltem arrivals
    t31_file = REPO_ROOT / meta.get("source_varsak_to_muze", {}).get("file", "")
    if t31_file.exists():
        t31_times = load_tsv_meltem_times(t31_file)
    elif tbl.get("T3_1_meltem_arrivals_weekday"):
        t31_times = tbl["T3_1_meltem_arrivals_weekday"]
    elif provisional:
        print("WARNING: T3:1 (Varsak→Müze) timetable source absent — no T3:1 trams will be generated.")
        t31_times = []
        is_prov = True
    else:
        print("ERROR: T3:1 timetable source file missing:")
        print(f"  {t31_file}")
        print("Place the TSV file or use --provisional.")
        sys.exit(1)

    # T3:0 Müze→Varsak Meltem departures
    t30_file = REPO_ROOT / meta.get("source_muze_to_varsak", {}).get("file", "")
    if t30_file.exists():
        t30_times = load_tsv_meltem_times(t30_file)
    elif tbl.get("T3_0_meltem_departures_weekday"):
        t30_times = tbl["T3_0_meltem_departures_weekday"]
    elif provisional:
        print("WARNING: T3:0 (Müze→Varsak) timetable source absent — no T3:0 trams will be generated.")
        t30_times = []
        is_prov = True
    else:
        print("ERROR: T3:0 timetable source file missing:")
        print(f"  {t30_file}")
        print("Place the TSV file or use --provisional.")
        sys.exit(1)

    return t30_times, t31_times, is_prov


def compute_departures(t30_meltem: list[str], t31_meltem: list[str],
                       params: dict, sim_start_s: int, sim_end_s: int):
    """
    Return list of dicts: {direction, meltem_hhmm, jct_sumo_s, sumo_depart_s}
    for trams whose junction crossing falls within [0, sim_end_s - sim_start_s].
    """
    speed = params["max_speed_ms"]
    dwell = params["dwell_meltem_s"]
    sim_len = sim_end_s - sim_start_s
    results = []

    for meltem_hhmm in t30_meltem:
        # T3:0: timetable gives DEPARTURE from Meltem stop (stop is before junction)
        # Tram leaves Meltem at meltem_s, then travels meltem_to_stopline_m to junction.
        meltem_s = hhmm_to_s(meltem_hhmm)
        meltem_to_jct_m = 186.6   # verified from sumolib
        jct_real_s = meltem_s + meltem_to_jct_m / speed
        jct_sumo_s = jct_real_s - sim_start_s
        if not (0 <= jct_sumo_s <= sim_len):
            continue
        # SUMO departure: tram enters edge 963340892#11 such that it arrives at
        # Meltem stop start at (meltem_s - dwell), then dwells dwell seconds, departs at meltem_s.
        # travel from edge start to Meltem stop start = T3_0_ENTRY_TO_MELTEM_M / speed
        entry_to_meltem_t = T3_0_ENTRY_TO_MELTEM_M / speed
        meltem_arrival_sumo = jct_sumo_s - (meltem_to_jct_m / speed) - dwell
        sumo_depart = meltem_arrival_sumo - entry_to_meltem_t
        # CLAUDE.md: negative departure times rejected by SUMO at runtime.
        # Clamp to 0; tram will already be partway along the approach.
        if sumo_depart < 0:
            sumo_depart = 0.0
        results.append({
            "direction": "T3:0",
            "meltem_hhmm": meltem_hhmm,
            "jct_sumo_s": jct_sumo_s,
            "sumo_depart": sumo_depart,
        })

    for meltem_hhmm in t31_meltem:
        # T3:1: timetable gives ARRIVAL at Meltem stop (stop is after junction)
        # Tram arrives at Meltem startPos at meltem_s. It must have crossed the junction
        # (meltem_stop_position_m after the start of 963340891#6) before that.
        # junction crossing is at the boundary of #3 → #6, i.e. 169.69m into the route.
        meltem_s = hhmm_to_s(meltem_hhmm)
        jct_to_meltem_m = 186.24   # stop startPos on 963340891#6
        jct_real_s = meltem_s - jct_to_meltem_m / speed
        jct_sumo_s = jct_real_s - sim_start_s
        if not (0 <= jct_sumo_s <= sim_len):
            continue
        # SUMO departure: tram enters 963340891#3 at start,
        # travels 169.69m to junction, then 186.24m to Meltem stop.
        entry_to_jct_m = 169.69
        sumo_depart = jct_sumo_s - entry_to_jct_m / speed
        if sumo_depart < 0:
            # Can't depart before sim start. Insert at t=0 with departPos so
            # it reaches the junction at jct_sumo_s.
            # departPos = entry_to_jct_m - jct_sumo_s * speed
            # Clamp to valid range.
            sumo_depart = 0.0
        results.append({
            "direction": "T3:1",
            "meltem_hhmm": meltem_hhmm,
            "jct_sumo_s": jct_sumo_s,
            "sumo_depart": sumo_depart,
        })

    return sorted(results, key=lambda x: x["sumo_depart"])


def write_route_xml(departures: list[dict], params: dict, out_path: Path,
                    is_provisional: bool):
    stamp = ("PROVISIONAL — tram_length_m and/or dwell_meltem_s are nominal, not verified"
             if is_provisional else "verified")
    tram_len = params["tram_length_m"]
    speed    = params["max_speed_ms"]
    dwell    = params["dwell_meltem_s"]

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<!-- T3 tram LOCAL route file  |  status: {stamp} -->',
        f'<!-- tram_length_m={tram_len}  dwell_meltem_s={dwell}  max_speed_ms={speed} -->',
        f'<!-- generated by rl/make_tram_routes.py — LOCAL segment only -->',
        '<routes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
        ' xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/routes_file.xsd">',
        f'  <vType id="pt_tram_local" vClass="tram" length="{tram_len}" maxSpeed="{speed}"'
        f' accel="1.0" decel="3.0" guiShape="rail"/>',
        f'  <route id="route_T3_0_local" edges="{T3_0_ROUTE}"/>',
        f'  <route id="route_T3_1_local" edges="{T3_1_ROUTE}"/>',
        "",
    ]

    n = 0
    for i, dep in enumerate(departures):
        vid = f"tram_{dep['direction'].replace(':','_')}_{i:03d}"
        d   = dep["direction"]
        t   = dep["sumo_depart"]
        jct = dep["jct_sumo_s"]
        mel = dep["meltem_hhmm"]
        route = "route_T3_0_local" if d == "T3:0" else "route_T3_1_local"
        lines.append(
            f'  <!-- {d}  meltem={mel}  jct_sumo={jct:.1f}s -->'
        )
        lines.append(
            f'  <vehicle id="{vid}" type="pt_tram_local" route="{route}" '
            f'depart="{t:.1f}" departLane="0" departSpeed="max"/>'
        )
        n += 1

    lines.append("</routes>")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {n} tram vehicles → {out_path}")
    if is_provisional:
        print("  *** FILE IS PROVISIONAL — do not use for performance evaluation ***")

    # Print junction crossing times for user review
    if departures:
        print(f"\n  {'Dir':<6}  {'Meltem':>6}  {'Jct crossing (SUMO t)':>22}  {'SUMO depart':>12}")
        print("  " + "-" * 52)
        for dep in departures:
            print(f"  {dep['direction']:<6}  {dep['meltem_hhmm']:>6}  "
                  f"{dep['jct_sumo_s']:>22.1f}s  {dep['sumo_depart']:>12.1f}s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim-start",   default="08:00")
    parser.add_argument("--sim-end",     default="09:00")
    parser.add_argument("--out-file",    default=str(DEFAULT_OUT))
    parser.add_argument("--provisional", action="store_true",
                        help="Allow null parameters; stamp output PROVISIONAL")
    parser.add_argument("--tram-length", type=float, default=None,
                        help="Override tram_length_m from YAML (e.g. 28, 33, 38)")
    args = parser.parse_args()

    tt = load_timetable()
    params, prov_params = resolve_params(tt, args.provisional)
    if args.tram_length is not None:
        params["tram_length_m"] = args.tram_length
    t30_times, t31_times, prov_tbl = resolve_timetable(tt, args.provisional)
    is_provisional = prov_params or prov_tbl

    sim_start_s = hhmm_to_s(args.sim_start)
    sim_end_s   = hhmm_to_s(args.sim_end)

    departures = compute_departures(t30_times, t31_times, params, sim_start_s, sim_end_s)
    write_route_xml(departures, params, Path(args.out_file), is_provisional)

    # E0: when both TSV files are present, run unit test and print junction crossing gaps.
    meta = tt.get("metadata", {})
    t31_src = REPO_ROOT / meta.get("source_varsak_to_muze", {}).get("file", "")
    t30_src = REPO_ROOT / meta.get("source_muze_to_varsak", {}).get("file", "")
    if t31_src.exists() and t30_src.exists():
        _run_unit_test_and_print_gaps(departures, params, sim_start_s, sim_end_s)


def _run_unit_test_and_print_gaps(departures: list[dict], params: dict,
                                   sim_start_s: int, sim_end_s: int):
    """E0: validate timetable round-trip and print crossing times + opposite-direction gaps."""
    speed = params["max_speed_ms"]

    t30_deps = sorted([d for d in departures if d["direction"] == "T3:0"],
                      key=lambda d: d["jct_sumo_s"])
    t31_deps = sorted([d for d in departures if d["direction"] == "T3:1"],
                      key=lambda d: d["jct_sumo_s"])

    print(f"\n{'='*62}")
    print(f"E0 — TSV timetable check  ({s_to_hhmmss(sim_start_s)}–{s_to_hhmmss(sim_end_s)})")
    print(f"{'='*62}")

    # Unit test: T3:1 Meltem arrivals
    EXPECTED_T31 = ["08:07", "08:18", "08:29", "08:40", "08:51"]
    sim_window_t31 = [d for d in t31_deps
                      if hhmm_to_s("08:00") - sim_start_s <= d["jct_sumo_s"]
                      <= hhmm_to_s("09:00") - sim_start_s]
    all_ok = True
    print(f"\n  T3:1 (Varsak→Müze) Meltem arrivals in 08:00–09:00:")
    print(f"  {'#':<3} {'Expected':>8}  {'From TSV':>8}  {'Diff':>6}")
    print(f"  {'-'*35}")
    for i, dep in enumerate(sim_window_t31):
        exp = EXPECTED_T31[i] if i < len(EXPECTED_T31) else "?"
        diff = hhmm_to_s(dep["meltem_hhmm"]) - (hhmm_to_s(exp) if exp != "?" else 0)
        ok = abs(diff) <= 10
        if not ok:
            all_ok = False
        print(f"  {i+1:<3} {exp:>8}  {dep['meltem_hhmm']:>8}  {diff:>+5}s  {'OK' if ok else 'FAIL'}")
    if len(sim_window_t31) != len(EXPECTED_T31):
        all_ok = False
        print(f"  COUNT: expected {len(EXPECTED_T31)}, got {len(sim_window_t31)}")
    print(f"  Unit test: {'PASS' if all_ok else 'FAIL'}")

    # Print all junction crossings
    print(f"\n  Junction crossings (SUMO t, both directions):")
    print(f"  {'Dir':<6}  {'Meltem':>6}  {'Jct (real)':>11}  {'SUMO t':>8}  {'Gap to prev opp':>15}")
    print(f"  {'-'*55}")

    all_crossings = sorted(t30_deps + t31_deps, key=lambda d: d["jct_sumo_s"])
    prev_by_dir = {"T3:0": None, "T3:1": None}
    for dep in all_crossings:
        d = dep["direction"]
        opp = "T3:1" if d == "T3:0" else "T3:0"
        jct_real = s_to_hhmmss(dep["jct_sumo_s"] + sim_start_s)
        gap_str = ""
        if prev_by_dir[opp] is not None:
            gap = dep["jct_sumo_s"] - prev_by_dir[opp]
            gap_str = f"{gap:+.0f}s"
        prev_by_dir[d] = dep["jct_sumo_s"]
        print(f"  {d:<6}  {dep['meltem_hhmm']:>6}  {jct_real:>11}  "
              f"{dep['jct_sumo_s']:>7.0f}s  {gap_str:>15}")
    print(f"{'='*62}\n")


if __name__ == "__main__":
    main()

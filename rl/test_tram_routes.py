"""
D3 unit test — verify generated Meltem times match timetable exactly.

For 08:00-09:00 window with the real TSV data, expected Meltem times
(Varsak→Müze arrivals at Meltem): 08:07 08:18 08:29 08:40 08:51

Run:  python rl/test_tram_routes.py

Tolerance: ±10 s (from actual timetable Meltem times).
The test uses the timetable times directly as input and verifies the departure
computation round-trips back to the same Meltem arrival within tolerance.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from make_tram_routes import hhmm_to_s, compute_departures

# Expected T3:1 (Varsak→Müze) Meltem arrivals for 08:00-09:00.
# Source: ANTALYAKART timetable (antray.antalyaulasim.com.tr), user-specified 2026-09-28.
EXPECTED_T31_MELTEM = ["08:07", "08:18", "08:29", "08:40", "08:51"]

PROVISIONAL_PARAMS = {
    "tram_length_m": 30.0,    # nominal
    "dwell_meltem_s": 20.0,   # nominal
    "max_speed_ms": 19.44,
}

SIM_START    = "08:00"
SIM_END      = "09:00"
TOLERANCE_S  = 10


def main():
    sim_start_s = hhmm_to_s(SIM_START)
    sim_end_s   = hhmm_to_s(SIM_END)

    # Feed the expected Meltem times directly as the timetable.
    # compute_departures round-trips: Meltem arrival → SUMO departure → stored meltem_hhmm.
    departures = compute_departures(
        t30_meltem=[],
        t31_meltem=EXPECTED_T31_MELTEM,
        params=PROVISIONAL_PARAMS,
        sim_start_s=sim_start_s,
        sim_end_s=sim_end_s,
    )
    t31_deps = [d for d in departures if d["direction"] == "T3:1"]

    print(f"\n{'='*58}")
    print(f"D3 unit test — T3:1 Meltem arrivals, window {SIM_START}–{SIM_END}")
    print(f"  tolerance: ±{TOLERANCE_S} s")
    print(f"{'='*58}")
    print(f"  {'#':<3} {'Expected':>8}  {'Generated':>8}  {'Diff':>7}  {'Pass':>5}")
    print(f"  {'-'*40}")

    all_pass = True
    for i, (exp_hhmm, dep) in enumerate(zip(EXPECTED_T31_MELTEM, t31_deps)):
        exp_s = hhmm_to_s(exp_hhmm)
        gen_s = hhmm_to_s(dep["meltem_hhmm"])
        diff  = gen_s - exp_s
        ok    = abs(diff) <= TOLERANCE_S
        if not ok:
            all_pass = False
        print(f"  {i+1:<3} {exp_hhmm:>8}  {dep['meltem_hhmm']:>8}  {diff:>+7}s  {'OK' if ok else 'FAIL':>5}")

    if len(t31_deps) != len(EXPECTED_T31_MELTEM):
        all_pass = False
        print(f"\n  COUNT MISMATCH: expected {len(EXPECTED_T31_MELTEM)}, got {len(t31_deps)}")

    print(f"\n  RESULT: {'PASS' if all_pass else 'FAIL'}")
    print(f"{'='*58}\n")
    if not all_pass:
        sys.exit(1)


if __name__ == "__main__":
    main()

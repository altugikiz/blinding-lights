"""
d2_d3_trace.py — D2 (reproduce health episodes on the Mac) + D3/D4 traces.

Runs each requested episode with per-second read-only recording and writes
  <out>/trace_<tag>_sec.csv        per-second state (phase, backlog, per-approach counts, reward terms)
  <out>/trace_<tag>_dec.csv        every decision (mask, raw argmax, q, obs, executed action)
  <out>/trace_<tag>_snap.csv       junction snapshots at the given times
  <out>/trace_<tag>_greens.csv     green intervals
  <out>/trace_<tag>_row.json       the episode metrics row (same keys as health)
Validation seeds only (101/102). Usage:
  python d2_d3_trace.py <tag> <ctrl_spec> <density> <seed> [snapshot_s,...]
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diag_core as D                                  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "results" / "real_plan_study" / "diagnosis" / "traces"


def wcsv(path, rows):
    if not rows:
        path.write_text("")
        return
    keys = list(rows[0].keys())
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main():
    tag, spec, dens, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    snaps = [float(x) for x in sys.argv[5].split(",")] if len(sys.argv) > 5 and sys.argv[5] else []
    OUT.mkdir(parents=True, exist_ok=True)
    dem, tram = D.eval_files(dens, seed)
    row, dec, sec, sn, greens = D.run(spec, dem, tram, seed, trace=True, reward_every_s=True,
                                      snapshot_at=snaps)
    wcsv(OUT / f"trace_{tag}_sec.csv", sec)
    wcsv(OUT / f"trace_{tag}_dec.csv", dec)
    wcsv(OUT / f"trace_{tag}_snap.csv", sn)
    wcsv(OUT / f"trace_{tag}_greens.csv", [{k: g.get(k, "") for k in ("phase", "start", "dur", "end", "truncated")}
                                            for g in greens])
    json.dump(row, open(OUT / f"trace_{tag}_row.json", "w"), indent=1, default=str)
    raw = [0] * 5
    for d in dec:
        if "raw" in d:
            raw[d["raw"]] += 1
    print(json.dumps({"tag": tag, "car_e3": row["car_e3"], "tram_delay": row["tram_delay"],
                      "gridlock": row["gridlock"], "n_arrived_cars": row["n_arrived_cars"],
                      "force_firings": row["force_firings"], "raw": raw}))


if __name__ == "__main__":
    main()

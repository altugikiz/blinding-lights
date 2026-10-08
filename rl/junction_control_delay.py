"""
junction_control_delay.py — per-vehicle, per-approach-lane delay at target TLS.

Measures, for each vehicle that traverses an incoming lane of the target signal:
  - control_delay_s: (time on approach lane) - (lane_length / lane_max_speed)
  - wait_time_s:     time vehicle spent waiting (accum. waiting time delta)
  - stopped:         bool, wait_time_s > 0

Reports cars (vClass != tram) and trams separately.

Usage inside a patched _sumo_step loop:
    tracker = JunctionControlDelayTracker(sumo_client)
    # call tracker.step() every sim second
    # at end: results = tracker.results()   → list[dict]
    #          summary = tracker.summary()  → dict with stats
"""

import statistics
from dataclasses import dataclass, field
from typing import Optional


APPROACH_LANES = [
    "336112873#4_0",   # idx 0  link 0
    "91763916#5_0",    # idx 1  link 4
    "91763916#5_1",    # idx 2  link 6
    "91763916#5_2",    # idx 3  link 7
    "963340892#11_0",  # idx 4  link 10  (T3:0 tram)
    "91763930#2_0",    # idx 5  link 11
    "963338738#0_0",   # idx 6  link 15
    "963338738#0_1",   # idx 7  link 17
    "963340891#3_0",   # idx 8  link 20  (T3:1 tram)
]

TRAM_LANES = {"963340892#11_0", "963340891#3_0"}

# Lane lengths and free-flow speeds (m and m/s, verified from sumolib)
_LANE_META = {
    "336112873#4_0":  (58.9,  27.8),
    "91763916#5_0":   (145.5, 27.8),
    "91763916#5_1":   (145.5, 27.8),
    "91763916#5_2":   (145.5, 27.8),
    "963340892#11_0": (541.1, 13.9),
    "91763930#2_0":   (130.1, 27.8),
    "963338738#0_0":  (208.2, 27.8),
    "963338738#0_1":  (208.2, 27.8),
    "963340891#3_0":  (169.7, 13.9),
}


@dataclass
class _VehicleEntry:
    lane_id: str
    entry_time: float
    accum_wait_at_entry: float
    is_tram: bool


class JunctionControlDelayTracker:
    """Attach to a sumo-rl environment and track approach-lane control delay."""

    def __init__(self, sumo_client, lane_free_spd=None):
        self._sumo = sumo_client
        self._active: dict[str, _VehicleEntry] = {}  # vid -> entry info
        self._results: list[dict] = []
        # optional per-lane free-flow speed override (m/s). Default None -> use the
        # hardcoded _LANE_META speed, so the original-net E3 (and the golden test) stay
        # bit-identical. The corrected-speed junction-only network passes the sourced
        # 50 km/h car-lane speeds so the free-flow baseline matches the lane limit.
        self._free_spd = dict(lane_free_spd) if lane_free_spd else {}

    def step(self, t: float) -> None:
        """Call once per simulation second with current sim time."""
        on_approach: set[str] = set()

        for lane_id in APPROACH_LANES:
            for vid in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                on_approach.add(vid)
                if vid not in self._active:
                    try:
                        accum = self._sumo.vehicle.getAccumulatedWaitingTime(vid)
                        vtype = self._sumo.vehicle.getTypeID(vid)
                        is_tram = "tram" in vtype.lower()
                    except Exception:
                        accum = 0.0
                        is_tram = lane_id in TRAM_LANES
                    self._active[vid] = _VehicleEntry(
                        lane_id=lane_id,
                        entry_time=t,
                        accum_wait_at_entry=accum,
                        is_tram=is_tram,
                    )

        departed = set(self._active.keys()) - on_approach
        for vid in departed:
            entry = self._active.pop(vid)
            try:
                accum_now = self._sumo.vehicle.getAccumulatedWaitingTime(vid)
            except Exception:
                accum_now = entry.accum_wait_at_entry

            lane_len, free_spd = _LANE_META.get(entry.lane_id, (100.0, 13.9))
            free_spd = self._free_spd.get(entry.lane_id, free_spd)
            free_flow_t = lane_len / free_spd
            time_on_lane = t - entry.entry_time
            control_delay = max(0.0, time_on_lane - free_flow_t)
            wait_time = max(0.0, accum_now - entry.accum_wait_at_entry)

            self._results.append({
                "vid": vid,
                "lane": entry.lane_id,
                "is_tram": entry.is_tram,
                "time_on_lane_s": round(time_on_lane, 1),
                "free_flow_s": round(free_flow_t, 1),
                "control_delay_s": round(control_delay, 1),
                "wait_time_s": round(wait_time, 1),
                "stopped": wait_time > 0.5,
            })

    def flush_active(self, t: float) -> None:
        """Finalize vehicles still on an approach lane at sim end.

        A vehicle that never leaves the approach (e.g. a tram that never gets a
        green in this window) is otherwise never recorded. Its delay is measured
        up to the flush time t so that indefinitely-blocked vehicles are counted.
        """
        for vid in list(self._active.keys()):
            entry = self._active.pop(vid)
            try:
                accum_now = self._sumo.vehicle.getAccumulatedWaitingTime(vid)
            except Exception:
                accum_now = entry.accum_wait_at_entry
            lane_len, free_spd = _LANE_META.get(entry.lane_id, (100.0, 13.9))
            free_spd = self._free_spd.get(entry.lane_id, free_spd)
            free_flow_t = lane_len / free_spd
            time_on_lane = t - entry.entry_time
            control_delay = max(0.0, time_on_lane - free_flow_t)
            wait_time = max(0.0, accum_now - entry.accum_wait_at_entry)
            self._results.append({
                "vid": vid,
                "lane": entry.lane_id,
                "is_tram": entry.is_tram,
                "time_on_lane_s": round(time_on_lane, 1),
                "free_flow_s": round(free_flow_t, 1),
                "control_delay_s": round(control_delay, 1),
                "wait_time_s": round(wait_time, 1),
                "stopped": wait_time > 0.5,
                "incomplete": True,
            })

    def results(self) -> list[dict]:
        return list(self._results)

    def summary(self) -> dict:
        """Return summary stats split by cars vs trams."""
        cars  = [r["control_delay_s"] for r in self._results if not r["is_tram"]]
        trams = [r["control_delay_s"] for r in self._results if r["is_tram"]]

        def _stats(vals: list[float], waits: list[float], stopped: list[bool]) -> dict:
            if not vals:
                return {"n": 0, "mean": float("nan"), "median": float("nan"),
                        "p95": float("nan"), "pct_stopped": float("nan"),
                        "mean_wait": float("nan")}
            srt = sorted(vals)
            p95_idx = int(0.95 * len(srt))
            n_stop = sum(1 for s in stopped if s)
            return {
                "n": len(vals),
                "mean": round(statistics.mean(vals), 2),
                "median": round(statistics.median(vals), 2),
                "p95": round(srt[min(p95_idx, len(srt)-1)], 2),
                "pct_stopped": round(100 * n_stop / len(vals), 1),
                "mean_wait": round(statistics.mean(waits), 2) if waits else float("nan"),
            }

        car_waits   = [r["wait_time_s"] for r in self._results if not r["is_tram"]]
        tram_waits  = [r["wait_time_s"] for r in self._results if r["is_tram"]]
        car_stop    = [r["stopped"]     for r in self._results if not r["is_tram"]]
        tram_stop   = [r["stopped"]     for r in self._results if r["is_tram"]]

        return {
            "cars":  _stats(cars,  car_waits,  car_stop),
            "trams": _stats(trams, tram_waits, tram_stop),
        }

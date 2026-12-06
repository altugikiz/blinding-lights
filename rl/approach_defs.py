"""
approach_defs.py — canonical approach-lane definitions for the target TLS.

Use this module in all code, reports and RESULTS.md instead of ad-hoc strings
such as "A_baha_w" / "B_meltem" / "C_baha_e" / "D_akdeniz".

Geometry source: sumolib, verified 2026-09-22.
Phase mapping: decoded from tlLogic state strings in osm.net.xml.gz.
"""

from dataclasses import dataclass, field
from typing import Tuple

TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"

# TLS green-phase states (from tlLogic in osm.net.xml.gz)
# sumo-rl green-phase index → raw state string
GREEN_PHASE_STATES = {
    0: "rrrrGGGGggrrrrrGGGggr",   # Meltem E+W through/right
    1: "GrrgGrrrrrGGrrgGrrrrG",   # Tram priority + partial baha rights
    2: "GGggrrrrrrrGGggrrrrrr",   # Baha N+S through/left/right
}
# Yellow states (between green phases)
YELLOW_STATES = {
    "rrrrGyyyyyrrrrrGyyyyr",  # after phase 0
    "GrrgyrrrrryGrrgyrrrry",  # after phase 1
    "yyyyrrrrrrryyyyrrrrrr",  # after phase 2
}

# Link-index → (from_edge, from_lane, to_edge, movement)
# Source: connection block in osm.net.xml.gz
LINK_MOVEMENTS = {
    0:  ("336112873#4",  0, "91763916#7",   "right"),
    1:  ("336112873#4",  0, "336112873#8",  "straight"),
    2:  ("336112873#4",  0, "963338738#3",  "left"),
    3:  ("336112873#4",  0, "91763930#6",   "U-turn"),
    4:  ("91763916#5",   0, "91763930#6",   "right"),
    5:  ("91763916#5",   0, "91763916#7",   "straight"),
    6:  ("91763916#5",   1, "91763916#7",   "straight"),
    7:  ("91763916#5",   2, "91763916#7",   "straight"),
    8:  ("91763916#5",   2, "336112873#8",  "left"),
    9:  ("91763916#5",   2, "963338738#3",  "U-turn"),
    10: ("963340892#11", 0, "963340892#14", "tram westbound"),
    11: ("91763930#2",   0, "963338738#3",  "right"),
    12: ("91763930#2",   0, "91763930#6",   "straight"),
    13: ("91763930#2",   0, "91763916#7",   "left"),
    14: ("91763930#2",   0, "336112873#8",  "U-turn"),
    15: ("963338738#0",  0, "336112873#8",  "right"),
    16: ("963338738#0",  0, "963338738#3",  "straight"),
    17: ("963338738#0",  1, "963338738#3",  "straight"),
    18: ("963338738#0",  1, "91763930#6",   "left"),
    19: ("963338738#0",  1, "91763916#7",   "U-turn"),
    20: ("963340891#3",  0, "963340891#6",  "tram eastbound"),
}


@dataclass(frozen=True)
class Approach:
    name: str
    edge: str
    lanes: Tuple[str, ...]
    length_m: float        # source: sumolib, verified
    speed_ms: float        # source: sumolib, verified
    n_lanes: int
    # sumo-rl green-phase indices (0,1,2) in which this approach has ANY green
    served_in_phases: Tuple[int, ...]
    # green-phase indices where ALL movements for this approach are protected (G/g)
    fully_served_phases: Tuple[int, ...]
    link_indices: Tuple[int, ...]  # TLS link indices belonging to this approach
    description: str
    # 200 m zone upstream edges: {edge_id: min_position_m}
    # vehicle on edge is in zone if its lane position >= min_position_m
    zone_upstream: dict = field(default_factory=dict, compare=False, hash=False)


APPROACHES: dict[str, Approach] = {
    "baha_north": Approach(
        name="baha_north",
        edge="336112873#4",
        lanes=("336112873#4_0",),
        length_m=58.9,
        speed_ms=27.8,
        n_lanes=1,
        served_in_phases=(1, 2),
        fully_served_phases=(2,),   # Phase 2 (Baha-through): all 4 links G/g
        # Phase 1 (Tram+rights): only straight (link 0) and right (link 3) are G;
        # left (link 2) and U-turn (link 1) remain r → shared-lane blocking risk
        link_indices=(0, 1, 2, 3),
        description="Baha Sürelsan Cd. northbound, single lane, 58.9 m",
        zone_upstream={
            "336112873#3": 0.0,          # 109.6 m, all within 200 m zone
            "91763900#0":  55.1,         # 196.1 m; zone starts at 55.1 m
            "91763930#6":  0.0,          # 58.7 m, all within 200 m zone
        },
    ),
    "meltem_east": Approach(
        name="meltem_east",
        edge="91763916#5",
        lanes=("91763916#5_0", "91763916#5_1", "91763916#5_2"),
        length_m=145.5,
        speed_ms=27.8,
        n_lanes=3,
        served_in_phases=(0,),
        fully_served_phases=(0,),   # Phase 0 (Meltem-through): all 6 links G/g
        # Phase 1 (Tram+rights): only link 4 (L0 right) gets G; links 5-9 stay r
        link_indices=(4, 5, 6, 7, 8, 9),
        description="Meltem Blv. eastbound, 3 lanes, 145.5 m",
        # NOTE: meltem_east and meltem_west are ALWAYS served together in Phase 0.
        # DQN cannot allocate green to one without the other.
        zone_upstream={
            "662641801#3": 130.8,        # 185.3 m; zone starts at 130.8 m
            "91763916#3":  111.0,        # 165.5 m; zone starts at 111.0 m
        },
    ),
    "baha_south": Approach(
        name="baha_south",
        edge="91763930#2",
        lanes=("91763930#2_0",),
        length_m=130.1,
        speed_ms=27.8,
        n_lanes=1,
        served_in_phases=(1, 2),
        fully_served_phases=(2,),   # Phase 2 (Baha-through): all 4 links G/g
        # Phase 1 (Tram+rights): only left (link 11) and U-turn (link 14) get G
        link_indices=(11, 12, 13, 14),
        description="Baha Sürelsan Cd. southbound, single lane, 130.1 m",
        zone_upstream={
            "336128150": 42.5,           # 112.4 m; zone starts at 42.5 m
            "91763930#1": 0.0,           # 2.4 m, all within zone
        },
    ),
    "meltem_west": Approach(
        name="meltem_west",
        edge="963338738#0",
        lanes=("963338738#0_0", "963338738#0_1"),
        length_m=208.2,
        speed_ms=27.8,
        n_lanes=2,
        served_in_phases=(0,),
        fully_served_phases=(0,),
        # Phase 1 (Tram+rights): only link 15 (L0 straight) gets G; links 16-19 stay r
        link_indices=(15, 16, 17, 18, 19),
        description="Meltem Blv. westbound, 2 lanes, 208.2 m",
        # NOTE: meltem_east and meltem_west are ALWAYS served together in Phase 0.
        zone_upstream={},              # 208.2 m > 200 m; zone starts at pos 8.2 m in lane
        # (no upstream edge needed; zone is entirely within the approach lane)
    ),
}

# Tram approaches (not part of APPROACHES since they are not car approaches)
TRAM_APPROACHES: dict[str, dict] = {
    "tram_t3_0": {
        "lane": "963340892#11_0",
        "length_m": 541.1,
        "speed_ms": 13.9,
        "link_index": 10,
        "served_in_phases": (1,),
        "description": "T3 Müze→Varsak (westbound at junction)",
    },
    "tram_t3_1": {
        "lane": "963340891#3_0",
        "length_m": 169.7,
        "speed_ms": 13.9,
        "link_index": 20,
        "served_in_phases": (1,),
        "description": "T3 Varsak→Müze (eastbound at junction)",
    },
}

# Phase coupling: these approach pairs are ALWAYS served together
# (the DQN cannot independently control them)
COUPLED_APPROACHES = [
    ("meltem_east", "meltem_west"),   # both in Phase 0 only
    ("baha_north",  "baha_south"),    # both in Phase 2 only (full green)
]

# Shared-lane blocking candidates:
# In phase 1 (Tram+rights), the left-turn link for baha_north (link 2) is red,
# so left-turn vehicles at the front block straight/right vehicles behind them.
# Similarly for baha_south (phase 1), and meltem_west lane 1 (link 19, 'g' in phase 0,
# may wait for gap against oncoming traffic).
SHARED_LANE_CANDIDATES = [
    {
        "lane": "336112873#4_0",
        "approach": "baha_north",
        "blocking_movements": ["left", "U-turn"],  # red in phase 1
        "phase_with_blocking": 1,
        "note": "left-turn (link 2) only green in phase 2; blocks phase-1 service",
    },
    {
        "lane": "91763930#2_0",
        "approach": "baha_south",
        "blocking_movements": ["straight", "right"],  # red in phase 1
        "phase_with_blocking": 1,
        "note": "straight/right (links 12,13) only green in phase 2; blocks phase-1 service",
    },
    {
        "lane": "963338738#0_1",
        "approach": "meltem_west",
        "blocking_movements": ["left"],  # link 19 is 'g' (yielding) in phase 0
        "phase_with_blocking": 0,
        "note": "left turn (link 19) is 'g' in phase 0; vehicle must yield to oncoming, "
                "blocking lane 1 throughput while signal is technically green",
    },
]

# Mapping from old eval_e.py names → canonical names (for backward compat / migration)
LEGACY_NAME_MAP = {
    "A_baha_w":  "baha_north",
    "B_meltem":  "meltem_east",
    "C_baha_e":  "baha_south",
    "D_akdeniz": "meltem_west",
}

ALL_CAR_APPROACH_NAMES = list(APPROACHES.keys())
ALL_LANE_IDS = [lane for a in APPROACHES.values() for lane in a.lanes]

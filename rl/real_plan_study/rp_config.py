"""
rp_config.py — constants of the real-plan study (PREREGISTRATION.md + Amendment 1).

Single source for: phase plan (parsed from the program add-files), green limits
(sumo/v2s/real_plan_limits.json + pre-registered assumptions), scenarios, tram detection,
decision schedule, and the SUMO command line (identical options to sumo-rl's launch, as in
rl/real_plan_prep/capacity_run.py and sumo_rl SumoEnvironment._start_simulation).
"""
from __future__ import annotations

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RL = REPO / "rl"
for p in (str(RL), os.path.join(os.environ["SUMO_HOME"], "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

RES = RL / "results" / "real_plan_study"
NET = REPO / "sumo" / "v2s" / "osm.net.xml.gz"
TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
TRAM_FILES = {"0809": REPO / "sumo" / "v2" / "v2.tram.0809.rou.xml",
              "1700": REPO / "sumo" / "v2" / "v2.tram.1700.rou.xml"}
FOES_JSON = RL / "results" / "real_plan_prep" / "foes.json"
LINK_TABLE = RL / "results" / "real_plan_prep" / "link_table.csv"

# ── scenarios (PREREGISTRATION §5) ─────────────────────────────────────────────
SCENARIOS = {
    "main": {"add": REPO / "sumo" / "v2s" / "tls_real_plan_uturn_sens.add.xml",
             "program": "real_plan_uturn_sens", "remove_uturn_trips": False},
    "sens": {"add": REPO / "sumo" / "v2s" / "tls_real_plan.add.xml",
             "program": "real_plan", "remove_uturn_trips": True},
}
# U-turn TLS movements as (from_edge, to_edge) (link_table.csv dir == 't')
UTURN_PAIRS = {("336112873#4", "91763930#6"), ("91763916#5", "963338738#3"),
               ("91763930#2", "336112873#8"), ("963338738#0", "91763916#7")}

# ── phase plan (§2) ─────────────────────────────────────────────────────────────
PHASES = ["P1", "P2", "P3", "P4", "PT"]          # action index order
PT = 4
SEQ = [0, 1, 2, 3]                              # replica / fixed-time sequence P1->P4
_LIM = json.load(open(REPO / "sumo" / "v2s" / "real_plan_limits.json", encoding="utf-8"))["phases"]
MIN_GREEN = {p: int(_LIM[p]["min_green_s"]) for p in PHASES[:4]}   # from plan: 8
MAX_GREEN = {p: int(_LIM[p]["max_green_s"]) for p in PHASES[:4]}   # from plan: 55/45/30/30
MIN_GREEN["PT"] = 8          # assumption (§2)
MAX_GREEN["PT"] = 30         # assumption (§2): PT cap
YELLOW_S = 3                 # assumption (§2)
ALLRED_S = 3                 # assumption (§2)
FIRST_DECISION_S = 8         # §2 decision schedule (= min green)
DECISION_STEP_S = 5          # §2 decision schedule
assert all(v == FIRST_DECISION_S for v in MIN_GREEN.values())

# ── detection (§3, Amendment 1 b) ──────────────────────────────────────────────
TRAM_LANES = ("963340892#11_0", "963340891#3_0")   # T3:0 westbound, T3:1 eastbound
TRAM_DETECT_M = 100.0        # approach detection, = MP+pTSP D100 (final config)
TRAM_NEAR_M = 12.0           # 60 s rule: tls_env.tram_max_stopline_wait near_m
TRAM_STOP_SPEED = 0.1        # 60 s rule: "nearly stopped"
TRAM_FORCE_S = 60.0          # 60 s rule threshold
ZONE_M = 200.0               # car sensing zone (obs / MP / reward)

# ── RL (§4a) ───────────────────────────────────────────────────────────────────
TRAM_WEIGHT = 30.0           # D6
TRAIN_LEVELS = [1.0, 1.5, 2.0, 2.5, 3.0]
TRAIN_DEMAND_SEED_LO, TRAIN_DEMAND_SEED_HI = 1_100_005, 1_599_999   # D8
SIGMA_PROBE_SEEDS = [1_100_000, 1_100_001, 1_100_002, 1_100_003, 1_100_004]  # D5
COLLAPSE_PROBE_SEED = 1_100_005                                            # D10
OBS_DIM = 31
TRAM_DIST_NORM = 600.0       # tls_env.TRAM_DIST_NORM

# ── design v2 (PREREGISTRATION Amendment 4) ───────────────────────────────────────
DESIGNS = ("v1", "v2")      # v1 = Phase B v1 (default, unchanged); v2 = Amendment 4
TRANS_S = YELLOW_S + ALLRED_S
# B: max-red threshold R_p = sum over the other vehicle phases q of (max green_q + 6 s)
#    + (PT cap 30 s + 6 s)  ->  P1 159, P2 169, P3 184, P4 184
MAXRED_R = {p: sum(MAX_GREEN[q] + TRANS_S for q in PHASES[:4] if q != p)
            + MAX_GREEN["PT"] + TRANS_S for p in PHASES[:4]}
JAM_M = 7.5                  # C: jam spacing per vehicle per lane (m)
DEADLOCK_NO_ARRIVAL_S = 300  # E: no car arrival for this long ...
DEADLOCK_MIN_VEH = 20        # E: ... while cars in network + backlog >= this
SIGMA_V2_JSON = "sigma_v2.json"


def sigma_file(design: str) -> str:
    return "sigma.json" if design == "v1" else SIGMA_V2_JSON


# ── v3 exploratory (PREREGISTRATION Amendment 5) ─────────────────────────────────
# forced_green is orthogonal to design and only meaningful with design="v2" and max-red ENFORCED
# (the RL): "fixed" = v2 behaviour (default; a max-red forced green is an ordinary green that the
# agent may end after the 8 s minimum); "actuated" = v3 (the forced green is extended with the
# municipal replica's gap-out test until gap-out or max green, see rp_scheduler.Scheduler).
FORCED_GREENS = ("fixed", "actuated")
FROZEN_BASELINES_YAML = RES / "frozen_baselines.yaml"


def replica_extension_params() -> tuple[float, float]:
    """(g_p seconds, d_det metres) of the frozen municipal replica (frozen_baselines.yaml,
    §6) — the ONLY source of the v3 extension parameters (no new parameter, Amendment 5.2)."""
    import yaml
    y = yaml.safe_load(open(FROZEN_BASELINES_YAML, encoding="utf-8"))["municipal_replica"]
    return float(y["g_p_s"]), float(y["d_det_m"])


LEVELNUM = {"1x": 1.0, "1.5x": 1.5, "2x": 2.0, "2.5x": 2.5, "3x": 3.0}
OVERLAY = ["--collision.check-junctions", "true", "--collision.action", "warn"]
SIM_SECONDS = 3600


def phase_plan(scenario: str) -> dict:
    """Parse the scenario's program: {name: (index, state)} plus green link sets."""
    sc = SCENARIOS[scenario]
    root = ET.parse(sc["add"]).getroot()
    tl = [t for t in root.iter("tlLogic") if t.get("programID") == sc["program"]][0]
    idx = {}
    for i, ph in enumerate(tl.findall("phase")):
        idx[ph.get("name")] = (i, ph.get("state"))
    green = {p: frozenset(k for k, c in enumerate(idx[p][1]) if c in "Gg") for p in PHASES}
    return {"index": idx, "green": green, "program": sc["program"], "add": str(sc["add"])}


def sumo_cmd(route_files: list[str], seed: int, scenario: str, tripinfo: str | None,
             collision_out: str | None) -> list[str]:
    """Same options as sumo-rl's launch (max-depart-delay -1, waiting-time-memory 1000,
    time-to-teleport -1, --seed, --no-warnings) + program add-file + safety overlay.
    --no-step-log only silences console output."""
    from sumo_bin import sumo_binary      # $SUMO_HOME/bin/sumo, PATH only if SUMO_HOME is unset
    cmd = [sumo_binary("sumo"), "-n", str(NET), "-r", ",".join(route_files),
           "--max-depart-delay", "-1", "--waiting-time-memory", "1000",
           "--time-to-teleport", "-1", "--seed", str(seed), "--no-warnings",
           "--no-step-log", "--additional-files", str(SCENARIOS[scenario]["add"])] + OVERLAY
    if tripinfo:
        cmd += ["--tripinfo-output", tripinfo]
    if collision_out:
        cmd += ["--collision-output", collision_out]
    return cmd

"""
make_jobs.py — writes the frozen Phase C job list rl/results/real_plan_study/phase_c/jobs.json
(PHASE_C_PLAN.md §5). Deterministic: re-running on the same kaggle-runs commit reproduces the file
byte for byte (checked by test_phase_c.py).

Usage: python make_jobs.py --kaggle-runs <checkout of branch kaggle-runs @ 831acc1 or later>
                           [--out <path>]

Model hashes are read from each run's MANIFEST.json (sha256 of final.zip) and re-verified against
the file itself. Nothing is simulated.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "rl" / "results" / "real_plan_study" / "phase_c" / "jobs.json"

ARMS = ("eps", "faithful")
TRAIN_SEEDS = list(range(4101, 4117))                 # Amendment 1 a
EVAL_SEEDS = list(range(10001, 10021))                # PREREGISTRATION §7
WINDOWS = ["0809", "1700"]                            # §7: n = 40 per cell
SCENARIOS = ["main", "sens"]                          # §5
DENSITIES = ["1x", "2x", "3x"]                        # §5
BASELINES = ["replica:3:20", "mp:headlink", "fixed"]  # frozen_baselines.yaml + §4d
DESIGN_DIR = {"v2": "rl/results/real_plan_study/phase_b_v2", "v1": "rl/results/real_plan_study/phase_b"}
HEALTH_CSV = "rl/results/real_plan_study/phase_b_v2/health/health_episodes.csv"
HEALTH_COMMIT = "831acc1"
HEALTH_CSV_SHA256 = "3ad66c761a9027b71e38c70932efb7df294d8d52b1b05cc93f6f21d050b4475c"
VALIDATION = {"seeds": [101, 102], "windows": ["0809", "1700"], "densities": ["1.5x", "2x"],
              "scenario": "main"}                     # B-addendum §1, PREREGISTRATION §6
COLLAPSE_PROBE = {"seed": 1_100_005, "density": "2x", "window": "0809", "scenario": "main"}  # D10
GATE = [                                              # 4 v2 health episodes (PHASE_C_PLAN §6)
    {"kind": "rl", "name": "eps_4101", "density": "1x", "seed": 101, "window": "0809"},
    {"kind": "rl", "name": "eps_4102", "density": "3x", "seed": 101, "window": "0809"},
    {"kind": "rl", "name": "faithful_4101", "density": "3x", "seed": 101, "window": "0809"},
    {"kind": "baseline", "name": "replica:3:20", "density": "1x", "seed": 101, "window": "0809"},
]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def model_entry(kr: Path, design: str, arm: str, seed: int) -> dict:
    rid = f"{arm}_{seed}"
    rel = f"{DESIGN_DIR[design]}/{rid}/final.zip"
    man = json.load(open(kr / DESIGN_DIR[design] / rid / "MANIFEST.json"))
    assert man.get("complete"), rid
    h = man["files"]["final.zip"]
    assert sha256(kr / rel) == h, f"sha256 mismatch {rel}"
    return {"model_path": rel, "model_sha256": h}


def rl_unit(kr, design, arm, seed, scenario, density) -> dict:
    label = f"{design}_{arm}_{seed}"
    return {"unit": f"{label}__{scenario}_{density}", "kind": "rl", "label": label, "design": design,
            "arm": arm, "train_seed": seed, "scenario": scenario, "density": density,
            **model_entry(kr, design, arm, seed)}


def base_unit(spec, scenario, density) -> dict:
    label = spec.replace(":", "-")
    # baselines run with the v2 code path in shadow mode (max-red never enforced; trajectory
    # byte-identical to v1 per Amendment 4 B/J), so their rows carry the shadow counts
    return {"unit": f"{label}__{scenario}_{density}", "kind": "baseline", "label": label,
            "design": "v2", "ctrl": spec, "scenario": scenario, "density": density}


def build(kr: Path) -> dict:
    cells = [("main", "1x"), ("main", "2x"), ("main", "3x"), ("sens", "1x"), ("sens", "2x"), ("sens", "3x")]
    units = []
    # tier 1: v2 models and baselines, primary cells first; tier 2: v1 (descriptive)
    for sc, d in cells:
        units += [base_unit(b, sc, d) for b in BASELINES]
        for s in TRAIN_SEEDS:
            units += [rl_unit(kr, "v2", arm, s, sc, d) for arm in ARMS]
    for sc, d in cells:
        for s in TRAIN_SEEDS:
            units += [rl_unit(kr, "v1", arm, s, sc, d) for arm in ARMS]
    for i, u in enumerate(units):
        u["order"] = i
    sel_models = [{"name": f"{arm}_{s}", "design": "v2", "arm": arm, "train_seed": s,
                   **model_entry(kr, "v2", arm, s)} for s in TRAIN_SEEDS for arm in ARMS]
    n_val = len(VALIDATION["seeds"]) * len(VALIDATION["windows"]) * len(VALIDATION["densities"])
    return {
        "frozen": True,
        "plan": "rl/results/real_plan_study/phase_c/PHASE_C_PLAN.md",
        "models_source": {"branch": "kaggle-runs", "commit": HEALTH_COMMIT},
        "eval_seeds": EVAL_SEEDS, "windows": WINDOWS, "scenarios": SCENARIOS, "densities": DENSITIES,
        "episodes_per_unit": len(EVAL_SEEDS) * len(WINDOWS),
        "n_units": len(units), "n_episodes": len(units) * len(EVAL_SEEDS) * len(WINDOWS),
        "units": units,
        "select_stage": {
            "validation": VALIDATION, "collapse_probe": COLLAPSE_PROBE,
            "models": sel_models, "baselines": ["replica:3:20", "mp:headlink"],
            "n_validation_episodes": (len(sel_models) + 2) * n_val,
            "n_probe_episodes": len(sel_models),
        },
        "gate": {"health_csv": HEALTH_CSV, "health_commit": HEALTH_COMMIT,
                 "health_csv_sha256": HEALTH_CSV_SHA256, "episodes": GATE},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaggle-runs", required=True)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    kr = Path(a.kaggle_runs)
    assert sha256(kr / HEALTH_CSV) == HEALTH_CSV_SHA256
    j = build(kr)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(j, f, indent=1)
        f.write("\n")
    print(f"{a.out}: {j['n_units']} units, {j['n_episodes']} episodes; select "
          f"{j['select_stage']['n_validation_episodes']} + {j['select_stage']['n_probe_episodes']} probe")


if __name__ == "__main__":
    main()

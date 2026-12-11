"""
make_jobs_v3.py — writes the frozen v3 job list rl/results/real_plan_study/v3_exploratory/jobs_v3.json
(PREREGISTRATION Amendment 5, V3_PLAN.md). EXPLORATORY. Deterministic: re-running it reproduces the
file byte for byte (checked by test_v3_jobs.py). Nothing is simulated.

  python make_jobs_v3.py [--out <path>]

Contents:
  train  16 runs eps_5101..eps_5116 (design v2 + forced_green actuated, eps arm, 200 000 steps,
         checkpoint every 10 000, sigma_v2 from sigma_v2.json), the smoke command of the gate and the
         D10 collapse probe; outputs under v3_exploratory/train/<run>/ on kaggle-runs.
  eval   seeds 20001-20020 x windows 0809/1700 (40 episodes per unit); units in this order:
           1. validation units (8 episodes each: seeds 101/102 x windows x 1.5x/2x, main): the 16 v3
              models, replica:3:20, mp:headlink;
           2. per cell (main 1x, 2x, 3x, sens 1x, 2x, 3x): fixed, mp:headlink, replica:3:20 and the
              16 v3 models;
           3. the 16 Phase B v2 eps models (mode v2), main 1x/2x/3x.
         Lane k of N runs the units with order % N == k.
  gate   4 platform-independent episodes on validation seed 101 (2 on the v2 code path, compared with
         the Kaggle health CSV @831acc1 and the Mac reference; 2 Phase B v2 models driven in v3 mode,
         compared with the Mac reference rl/cloud/reference/v3/gate_episodes_mac.csv).
v3 model hashes do not exist yet: the eval stage reads them from each training run's MANIFEST.json
and freezes them in v3_exploratory/eval/MODELS.json on the first eval session.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RES = REPO / "rl" / "results" / "real_plan_study"
V3_REL = "rl/results/real_plan_study/v3_exploratory"
OUT = REPO / V3_REL / "jobs_v3.json"

TRAIN_SEEDS = list(range(5101, 5117))                  # Amendment 5.3
EVAL_SEEDS = list(range(20001, 20021))                 # Amendment 5.4
WINDOWS = ["0809", "1700"]
SCENARIOS = ["main", "sens"]
DENSITIES = ["1x", "2x", "3x"]
BASELINES = ["fixed", "mp:headlink", "replica:3:20"]
VAL_BASELINES = ["replica:3:20", "mp:headlink"]
VALIDATION = {"seeds": [101, 102], "windows": ["0809", "1700"], "densities": ["1.5x", "2x"], "scenario": "main"}
COLLAPSE_PROBE = {"seed": 1_100_005, "density": "2x", "window": "0809", "scenario": "main"}
SMOKE_ARGS = ["--seed", "5101", "--steps", "10000", "--ckpt-interval", "2500", "--design", "v2",
              "--arm", "eps", "--forced-green", "actuated"]
HEALTH = {"health_csv": "rl/results/real_plan_study/phase_b_v2/health/health_episodes.csv",
          "health_commit": "831acc1",
          "health_csv_sha256": "3ad66c761a9027b71e38c70932efb7df294d8d52b1b05cc93f6f21d050b4475c"}
GATE = [
    {"tag": "gate_v2_eps_4101_main_1x_101_0809", "kind": "rl", "model": "eps_4101", "mode": "v2",
     "density": "1x", "health_tag": "eps_4101_1x_101"},
    {"tag": "gate_replica-3-20_main_1x_101_0809", "kind": "baseline", "ctrl": "replica:3:20", "mode": "v2",
     "density": "1x", "health_tag": "replica-3-20_1x_101"},
    {"tag": "gate_v3mode_eps_4102_main_2x_101_0809", "kind": "rl", "model": "eps_4102", "mode": "v3",
     "density": "2x", "health_tag": None},
    {"tag": "gate_v3mode_eps_4101_main_3x_101_0809", "kind": "rl", "model": "eps_4101", "mode": "v3",
     "density": "3x", "health_tag": None},
]
GATE_REF = "rl/cloud/reference/v3/gate_episodes_mac.csv"
MAC_SMOKE_REF = "rl/cloud/reference/v3/mac_smoke_v3.json"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def v2_models() -> list[dict]:
    """The 16 Phase B v2 eps final models, path + sha256 exactly as in the frozen phase_c/jobs.json."""
    pc = json.load(open(RES / "phase_c" / "jobs.json", encoding="utf-8"))
    by = {m["name"]: m for m in pc["select_stage"]["models"]}
    return [{"name": f"eps_{s}", "model_path": by[f"eps_{s}"]["model_path"],
             "model_sha256": by[f"eps_{s}"]["model_sha256"]} for s in range(4101, 4117)]


def build() -> dict:
    sig = json.load(open(RES / "sigma_v2.json", encoding="utf-8"))
    runs = [{"run": f"eps_{s}", "seed": s, "order": i} for i, s in enumerate(TRAIN_SEEDS)]
    v2 = v2_models()
    units = []

    def v3_unit(s, sc, d, block="eval"):
        lab = f"v3_eps_{s}"
        return {"unit": f"{'val__' if block == 'validation' else ''}{lab}" + ("" if block == "validation" else f"__{sc}_{d}"),
                "kind": "rl", "label": lab, "mode": "v3", "train_seed": s, "scenario": sc,
                "density": d, "block": block, "model": {"source": "v3_train", "run": f"eps_{s}"}}

    def base_unit(spec, sc, d, block="eval"):
        lab = spec.replace(":", "-")
        return {"unit": f"{'val__' if block == 'validation' else ''}{lab}" + ("" if block == "validation" else f"__{sc}_{d}"),
                "kind": "baseline", "label": lab, "mode": "v2", "ctrl": spec, "scenario": sc,
                "density": d, "block": block}

    # 1. validation units (density/scenario fields are placeholders; episodes come from VALIDATION)
    units += [v3_unit(s, "main", "val", "validation") for s in TRAIN_SEEDS]
    units += [base_unit(b, "main", "val", "validation") for b in VAL_BASELINES]
    # 2. v3 + baselines, primary cells first
    for sc in SCENARIOS:
        for d in DENSITIES:
            units += [base_unit(b, sc, d) for b in BASELINES]
            units += [v3_unit(s, sc, d) for s in TRAIN_SEEDS]
    # 3. v2 eps re-evaluation, main only
    for d in DENSITIES:
        for m in v2:
            units.append({"unit": f"v2_{m['name']}__main_{d}", "kind": "rl", "label": f"v2_{m['name']}",
                          "mode": "v2", "train_seed": int(m["name"].split("_")[1]), "scenario": "main",
                          "density": d, "block": "eval",
                          "model": {"source": "kaggle-runs", "model_path": m["model_path"],
                                    "model_sha256": m["model_sha256"]}})
    for i, u in enumerate(units):
        u["order"] = i
    n_val = len(VALIDATION["seeds"]) * len(VALIDATION["windows"]) * len(VALIDATION["densities"])
    n_eval = len(EVAL_SEEDS) * len(WINDOWS)
    n_ep = sum(n_val if u["block"] == "validation" else n_eval for u in units)
    gate_ref = REPO / GATE_REF
    return {
        "frozen": True, "exploratory": True,
        "plan": f"{V3_REL}/V3_PLAN.md", "amendment": "PREREGISTRATION Amendment 5",
        "train": {"arm": "eps", "design": "v2", "forced_green": "actuated", "seeds": TRAIN_SEEDS,
                  "steps": 200_000, "ckpt_interval": 10_000, "sigma_v2": sig["sigma"],
                  "sigma_v2_json_sha256": sha256(RES / "sigma_v2.json"), "out_rel": f"{V3_REL}/train",
                  "runs": runs, "smoke_args": SMOKE_ARGS, "collapse_probe": COLLAPSE_PROBE,
                  "mac_smoke_reference": MAC_SMOKE_REF,
                  "mac_smoke_reference_sha256": sha256(REPO / MAC_SMOKE_REF),
                  "kaggle_smoke_reference": "rl/cloud/reference/kaggle_smoke_reference_v3.json "
                                            "(created on kaggle-runs by the first passing Intel gate)"},
        "eval": {"eval_seeds": EVAL_SEEDS, "windows": WINDOWS, "scenarios": SCENARIOS, "densities": DENSITIES,
                 "episodes_per_unit": n_eval, "validation": VALIDATION, "validation_episodes_per_unit": n_val,
                 "n_units": len(units), "n_episodes": n_ep, "out_rel": f"{V3_REL}/units", "units": units},
        "v2_models": v2,
        "gate": {**HEALTH, "episodes": GATE, "seed": 101, "window": "0809", "scenario": "main",
                 "mac_reference": GATE_REF, "mac_reference_sha256": sha256(gate_ref)},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    j = build()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(j, f, indent=1)
        f.write("\n")
    e = j["eval"]
    print(f"{a.out}: train {len(j['train']['runs'])} runs; eval {e['n_units']} units, {e['n_episodes']} episodes; "
          f"sha256 {sha256(Path(a.out))}")


if __name__ == "__main__":
    main()

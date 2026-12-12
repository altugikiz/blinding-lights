"""
record_realplan.py — record ONE evaluation episode of the real-plan study (v3 exploratory block)
into a Unity replay folder (contract v1.0). Demo artifact only.

Adapter for record_episode.py, which can only drive the final-reference controllers (sumo-rl
path). The real-plan study runs its own TraCI loop (rp_episode.RPEpisode), so this file:
  * builds the episode spec from the FROZEN jobs_v3.json unit and calls
    v3_episode.run_spec(...) — the exact call rl/cloud/v3_kaggle.py makes for an evaluation
    episode (after pc_episode.redirect_demand into a scratch work dir);
  * verifies the RL model's sha256 against eval/MODELS.json before loading it;
  * records with a process-local, read-only hook: rp_episode.Collector.step is wrapped at
    runtime (no study file is edited) so that, after the study's own per-second collector,
    record_episode.Recorder reads positions / signal state with TraCI getters only.
No study controller, environment, config, frozen file or result is modified; nothing is written
under rl/results.

Phase labels: the real plan has greens P1..P4 and PT (not the 0/1/2 of the final reference
config), so signals.csv.gz `phase` holds the scheduler's own phase name for greens ("P1".."P4",
"PT"), "yellow" for a Y:a->b interval and "allred" for an AR:a->b clearance interval (in the real
plan, links that continue into the next green keep G during AR — see the `state` column). This is
recorded in manifest.json `phase_labels`.

CLI:
  python replay/record_realplan.py --label replica-3-20 --scenario main --density 2x \
      --seed 20011 --window 0809 --out replay/demo/realplan_replica-3-20_main2x_20011_0809 \
      --work <scratch dir>
"""
from __future__ import annotations
import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "rl" / "real_plan_study" / "v3"))

import record_episode as RE        # noqa: E402  (Recorder, writers, stored comparison, helpers)
import v3_episode as V             # noqa: E402  (run_spec, frozen_jobs; puts the study on sys.path)
import rp_config as C              # noqa: E402
import rp_episode                  # noqa: E402
import traci                       # noqa: E402

V3DIR = REPO / V.V3_REL
MODELS_JSON = V3DIR / "eval" / "MODELS.json"
PER_EPISODE = V3DIR / "per_episode.csv"
RECORDER_VERSION = "realplan-adapter/1.0 (v3_episode.run_spec + read-only Collector.step hook)"


# ───────────────────────── spec / model from the frozen files ─────────────────────────
def frozen_spec(label, scenario, density, seed, window):
    """The evaluation spec for (label, scenario, density), exactly as the frozen jobs_v3.json
    unit defines it, plus seed/window. run_spec re-checks the seed against the frozen file."""
    jobs = V.frozen_jobs()
    units = [u for u in jobs["eval"]["units"] if u["label"] == label and u["scenario"] == scenario
             and u["density"] == density and u["block"] == "eval"]
    if len(units) != 1:
        raise SystemExit(f"expected one frozen eval unit for {label}/{scenario}/{density}, got {len(units)}")
    u = units[0]
    if seed not in jobs["eval"]["eval_seeds"] or window not in jobs["eval"]["windows"]:
        raise SystemExit(f"seed {seed} / window {window} not in the frozen evaluation block")
    spec = {k: u.get(k) for k in ("unit", "kind", "label", "mode", "ctrl", "train_seed",
                                  "scenario", "density", "block")}
    spec.update({"seed": int(seed), "window": window})
    return spec, u


def verified_model(unit):
    """Model path + sha256 from eval/MODELS.json; refuse if the file on disk differs."""
    if unit["kind"] != "rl":
        return None, None
    run = unit["model"]["run"]
    m = json.load(open(MODELS_JSON))["models"][run]
    path = REPO / m["model_path"]
    got = RE.sha256_file(path)
    if got != m["model_sha256"]:
        raise SystemExit(f"model sha256 mismatch for {run}: disk {got} != MODELS.json {m['model_sha256']}")
    return m["model_path"], got


def stored_row(label, scenario, density, seed, window):
    """The matching per_episode.csv row as raw strings (first line of the file is a comment)."""
    with open(PER_EPISODE) as f:
        next(f)
        for r in csv.DictReader(f):
            if (r["label"] == label and r["scenario"] == scenario and r["density"] == density
                    and int(r["seed"]) == seed and r["window"] == window and r["block"] == "eval"):
                return r
    return None


def stored_cell(label, scenario, density):
    with open(PER_EPISODE) as f:
        next(f)
        return [r for r in csv.DictReader(f) if r["label"] == label and r["scenario"] == scenario
                and r["density"] == density and r["block"] == "eval"]


# ───────────────────────── recorder for the real-plan phase set ─────────────────────────
class RealPlanRecorder(RE.Recorder):
    """record_episode.Recorder plus the real-plan phase name per second, and green->green
    switches / not-cleared-at-onset computed on the real plan's green link sets (the base class
    uses the final-config 0/1/2 greens, which never match the real plan's states)."""
    def __init__(self, lane_speed, plan):
        super().__init__(lane_speed)
        self.plan = plan
        self.phase_name = {}            # t -> TLS phase name (getPhaseName, read-only)
        self.rp_last_green = None
        self.rp_switches = 0
        self.rp_notclear_onsets = 0
        self.rp_notclear_veh = 0

    def record(self, sumo):
        t = int(round(sumo.simulation.getTime()))
        new_t = t not in self._seen_t
        super().record(sumo)
        if not new_t:
            return
        name = sumo.trafficlight.getPhaseName(C.TLS)
        self.phase_name[t] = name
        if name in C.PHASES:
            if self.rp_last_green is not None and name != self.rp_last_green:
                self.rp_switches += 1
                red_now = self.plan["green"][self.rp_last_green] - self.plan["green"][name]
                n = sum(sumo.lane.getLastStepVehicleNumber(ln)
                        for ln, k in (self.imap or {}).items() if k in red_now)
                if n > 0:
                    self.rp_notclear_onsets += 1
                    self.rp_notclear_veh += n
            self.rp_last_green = name


def label_phase(name):
    if name in C.PHASES:
        return name
    if name.startswith("Y:"):
        return "yellow"
    if name.startswith("AR:"):
        return "allred"
    raise ValueError(f"unknown phase name {name!r}")


def signal_rows(rec):
    out, prev, since = [], None, 0
    for t, st in sorted(rec.sig):
        since = since + 1 if st == prev else 1
        prev = st
        out.append((t, st, label_phase(rec.phase_name[t]), since))
    return out


def transition_problems(rec):
    """Every switch must be exactly Y 3 s then AR 3 s then a green (episode-end cut excepted)."""
    runs = []
    for t in sorted(rec.phase_name):
        n = rec.phase_name[t]
        if runs and runs[-1][0] == n:
            runs[-1][1] += 1
        else:
            runs.append([n, 1, t])
    bad = []
    for i, (n, d, t) in enumerate(runs):
        last = i == len(runs) - 1
        if n.startswith("Y:"):
            nxt = runs[i + 1] if not last else None
            if (d != C.YELLOW_S and not last) or (nxt and not nxt[0].startswith("AR:")):
                bad.append({"t": t, "phase": n, "dur": d})
        elif n.startswith("AR:"):
            prv = runs[i - 1] if i else None
            if (d != C.ALLRED_S and not last) or not (prv and prv[0].startswith("Y:")):
                bad.append({"t": t, "phase": n, "dur": d})
    return bad


# ───────────────────────── main ─────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True, help="per_episode.csv label, e.g. replica-3-20 or v3_eps_5107")
    ap.add_argument("--scenario", required=True, choices=list(C.SCENARIOS))
    ap.add_argument("--density", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--window", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", required=True, help="scratch dir for generated demand files")
    a = ap.parse_args()

    spec, unit = frozen_spec(a.label, a.scenario, a.density, a.seed, a.window)
    model_rel, model_sha = verified_model(unit)
    V.PE.redirect_demand(a.work)                       # as v3_kaggle.py, before run_spec

    plan = C.phase_plan(a.scenario)
    lane_speed, _ = RE.lane_speed_map()
    rec = RealPlanRecorder(lane_speed, plan)
    holder = {}
    orig_step, orig_start = rp_episode.Collector.step, rp_episode.RPEpisode.start

    def hooked_step(self, t):                          # study collector first, then read-only recording
        orig_step(self, t)
        rec.record(traci)

    def hooked_start(self):                            # keep a reference to read scheduler logs afterwards
        orig_start(self)
        holder["ep"] = self

    rp_episode.Collector.step, rp_episode.RPEpisode.start = hooked_step, hooked_start
    try:
        row, greens, fx = V.run_spec(spec, str(REPO / model_rel) if model_rel else None, dry_run=False)
    finally:
        rp_episode.Collector.step, rp_episode.RPEpisode.start = orig_step, orig_start
    sched = holder["ep"].sched
    demand_file = holder["ep"].demand_file

    # ── metrics: all from the live episode row / live recorder (contract A1) ──
    metrics = {"car_e3_s": RE._num(row["car_e3"]), "tram_delay_s": RE._num(row["tram_delay"]),
               "ambulance": None,
               "n_arrived_cars": int(row["n_arrived_cars"]), "n_scheduled_cars": int(row["n_scheduled_cars"]),
               "gridlock": int(row["gridlock"]),
               "collisions": rec.norm_coll, "teleports": len(rec.teleports),
               "junction_internal_collision_warnings": len(rec.int_coll),
               "notclear_at_green_onset": rec.rp_notclear_onsets, "notclear_vehicles": rec.rp_notclear_veh,
               "phase_switches": rec.rp_switches}

    # ── stored comparison vs per_episode.csv (column names mapped to record_episode's candidates) ──
    st = stored_row(a.label, a.scenario, a.density, a.seed, a.window)
    if st is None:
        raise SystemExit("no stored per_episode.csv row for this episode")
    keys = {"car_e3": "car_e3", "tram_delay": "tram_delay", "n_arrived_cars": "n_arrived_cars",
            "n_scheduled_cars": "n_scheduled_cars", "gridlock": "gridlock", "collisions": "coll_normal",
            "internal_collisions": "coll_internal", "teleports": "teleports"}
    st_raw = {k: st[v] for k, v in keys.items()}
    st_num = {k: float(v) for k, v in st_raw.items()}
    stored_comparison = RE._build_stored_comparison(metrics, st_num, st_raw)

    cell = stored_cell(a.label, a.scenario, a.density)

    def pctl(col, val):
        vals = [float(r[col]) for r in cell if r[col] != ""]
        return round(100.0 * sum(v < val for v in vals) / len(vals), 1) if vals and val is not None else None
    metrics["percentile_in_cell"] = {"cell": f"real_plan_study v3_exploratory {a.label} {a.scenario} {a.density}",
                                     "n_in_cell": len(cell), "car_e3": pctl("car_e3", metrics["car_e3_s"]),
                                     "tram_delay": pctl("tram_delay", metrics["tram_delay_s"])}
    metrics["stored_comparison"] = stored_comparison

    # ── built-in validation ──
    problems = []
    for r in rec.veh:
        lim = lane_speed.get(r[9])
        if lim is not None and r[8] > lim * rec.speedfac.get(r[1], 1.0) + 1.0:
            problems.append(f"speed {r[8]} on {r[9]} at t={r[0]} {r[1]}")
            break
    bad_tr = transition_problems(rec)
    if bad_tr:
        problems.append(f"{len(bad_tr)} transitions not Y{C.YELLOW_S}+AR{C.ALLRED_S}: {bad_tr[:3]}")
    # conflicting green / G->r / r->y: the study's own live per-link checks (rp_episode.Collector)
    for k in ("viol_conflict", "viol_g_to_r", "viol_r_to_y"):
        if int(row[k]):
            problems.append(f"{k}={row[k]}")
    problems += [f"stored_comparison mismatch {k}: replay={v['replay']} stored={v['stored']} (tol {v['tolerance']})"
                 for k, v in stored_comparison.items() if v["status"] == "mismatch"]

    # ── write files ──
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sig_rows = signal_rows(rec)
    events = RE.build_events(rec, None, None, None)
    events += [(int(t), "tram_force", "", f"60 s tram rule fired during {fp}") for t, fp in sched.force_events]
    events.sort(key=lambda e: (e[0], e[1]))
    RE._write_vehicles(out / "vehicles.csv.gz", rec.veh)
    RE._write_signals(out / "signals.csv.gz", sig_rows)
    RE._write_events(out / "events.csv", events)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=1), encoding="utf-8", newline="\n")

    net = json.load(open(RE.NETDIR / "network.json"))
    cs = net["coordinate_system"]
    is_rl = unit["kind"] == "rl"
    if is_rl:
        name = (f"RL {a.label} (v3 exploratory, k_v3 candidate): design v2, max-red enforced, "
                f"forced-green actuated")
        design = {"design": "v2", "maxred_enforced": True, "forced_green": "actuated", "mode": "v3",
                  "equivalent_cli": "--design v2 --forced-green actuated"}
    else:
        name = f"{a.label} (municipal-plan replica, frozen baseline {unit['ctrl']})"
        design = {"design": "v2", "maxred_enforced": False, "maxred_shadow": True, "forced_green": None,
                  "mode": "v2", "ctrl_spec": unit["ctrl"], "equivalent_cli": "rp_run.py --ctrl replica:3:20 --design v2"}
    commit = RE.git_commit()
    files = [{"name": n, "sha256": RE.sha256_file(out / n)}
             for n in ("vehicles.csv.gz", "signals.csv.gz", "events.csv", "metrics.json")]
    manifest = {
        "contract_version": "1.0",
        "scenario": f"realplan_{a.scenario}_{a.density}",
        "single_episode_note": ("One deterministic episode, not a statistical result; see "
                                "rl/results/real_plan_study/v3_exploratory/RESULTS_V3.md (EXPLORATORY)."),
        "controller": {"name": name, "model_file": model_rel, "sha256": model_sha},
        "seed": a.seed, "window": {"key": a.window, "wall_clock_start": {"0809": "08:00", "1700": "17:00"}[a.window]},
        "density": a.density, "all_red_s": C.ALLRED_S,
        "decision_mode": (f"real_plan_scheduler (first decision at {C.FIRST_DECISION_S} s of green, "
                          f"then every {C.DECISION_STEP_S} s)"),
        "ambulance": {"enabled": False, "approach": None, "depart_s": None},
        "sumo_version": RE.sumo_version(), "git_commit": commit,
        "step_length_s": 1.0, "decision_interval_s": float(C.DECISION_STEP_S),
        "time_range_s": [min(r[0] for r in sig_rows), max(r[0] for r in sig_rows)],
        "coordinate_system": {k: cs[k] for k in ("origin", "netOffset", "convBoundary", "projParameter",
                                                 "unity_mapping")},
        "metrics_ref": "metrics.json",
        "study": {"name": "real-plan study, v3 exploratory follow-up (PREREGISTRATION Amendment 5)",
                  "exploratory": True, "label": a.label, "jobs_unit": unit["unit"], "scenario_key": a.scenario,
                  "tls_program": plan["program"], "design_flags": design,
                  "selection_rule": ("(seed, window) = the v3_eps_5107 main-2x eval episode whose car E3 is "
                                     "closest to that model's main-2x mean (ties: lowest seed, then 0809); "
                                     "both controllers replay the same (seed, window)")},
        "phase_labels": {"greens": C.PHASES, "yellow": "Y:a->b interval (3 s)",
                         "allred": "AR:a->b clearance (3 s); links continuing into the next green keep G",
                         "note": ("real-plan phases; replay/network/phases.json describes the final-reference "
                                  "0/1/2 plan and does not apply to these replays — use the state column")},
        "provenance": {
            "source_commit": commit, "recorder_version": RECORDER_VERSION,
            "episode_driver": "rl/real_plan_study/v3/v3_episode.py run_spec (as rl/cloud/v3_kaggle.py)",
            "jobs_v3_sha256": RE.sha256_file(V.JOBS_V3),
            "frozen_baselines_sha256": RE.sha256_file(C.FROZEN_BASELINES_YAML),
            "net_file": "sumo/v2s/osm.net.xml.gz", "net_sha256": RE.sha256_file(C.NET),
            "tls_add_file": Path(plan["add"]).relative_to(REPO).as_posix(), "tls_add_sha256": RE.sha256_file(plan["add"]),
            "tram_file": C.TRAM_FILES[a.window].relative_to(REPO).as_posix(),
            "tram_sha256": RE.sha256_file(C.TRAM_FILES[a.window]),
            "demand_file_name": Path(demand_file).name, "demand_sha256": RE.sha256_file(demand_file),
            "demand_generator": "rl/real_plan_study/rp_demand.py",
            "stored_row": "rl/results/real_plan_study/v3_exploratory/per_episode.csv",
            "provisional": "network and demand are PROVISIONAL (see CLAUDE.md provenance sections)",
        },
        "files": files,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    problems += RE.SC.validate_folder(out, RE.NETDIR)

    print(json.dumps({"out": str(out), "label": a.label, "seed": a.seed, "window": a.window,
                      "metrics": {k: metrics[k] for k in ("car_e3_s", "tram_delay_s", "gridlock", "collisions",
                                                          "teleports", "junction_internal_collision_warnings",
                                                          "phase_switches")},
                      "stored_comparison": {k: v["status"] for k, v in stored_comparison.items()},
                      "n_veh_rows": len(rec.veh), "n_sig_rows": len(sig_rows), "n_events": len(events),
                      "validation": "PASS" if not problems else "FAIL", "problems": problems[:10]}, indent=1))
    if problems:
        sys.exit(2)


if __name__ == "__main__":
    main()

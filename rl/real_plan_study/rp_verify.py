"""
rp_verify.py — STEP 3 verification of the real-plan implementation (validation seed 101 only).

Writes rl/results/real_plan_study/verify/ (batch outputs, tables) and VERIFICATION.md.
Parts:
  A static: every phase/transition state of both programs, no two foes moving at once; per-link
    transition rules (no r->y, no G->r without y)
  B runtime batch: {fixed, replica:3:40, mp:headlink, mp:full, rl_random} x {main, sens} x
    {1x, 3x}, seed 101, window 0809, parity guard on — run with MAX_WORKERS=4 and again with
    MAX_WORKERS=1 (outputs must be identical)
  C in-process repeat of one episode per controller (must equal the batch row)
  D transition sequence: every change = 3 s Y:a->b then 3 s AR:a->b then green b (per second)
  E parity guard negative test (a controller that reads TraCI directly must be caught)
  F scheduler mask unit tests; decision-schedule green durations; obs-derived vs exact mask
  G RL env: obs length 31; fixed-time imitation through RPEnv == rp_run fixed
"""
from __future__ import annotations

import csv
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np                                        # noqa: E402
import torch as th                                        # noqa: E402

import rp_config as C                                     # noqa: E402
import rp_demand                                          # noqa: E402
import rp_episode                                         # noqa: E402
from rp_controllers import FixedTime                      # noqa: E402
from rp_detectors import ParityGuard                      # noqa: E402
from rp_masked_dqn import mask_from_obs                   # noqa: E402
from rp_run import run_one, tag_of                        # noqa: E402
from rp_scheduler import Scheduler                        # noqa: E402

OUT = C.RES / "verify"
CTRLS = ["fixed", "replica:3:40", "mp:headlink", "mp:full", "rl_random"]
SEED, WIN = 101, "0809"
SKIP_COLS = set()   # every column must match across repeats / worker counts


def jobs():
    return [{"ctrl": c, "scenario": s, "density": d, "seed": SEED, "window": WIN, "guard": True}
            for c in CTRLS for s in ("main", "sens") for d in ("1x", "3x")]


def run_batch(workers: int, outdir: Path):
    jf = OUT / "jobs.json"
    json.dump(jobs(), open(jf, "w"), indent=1)
    env = dict(os.environ, MAX_WORKERS=str(workers))
    r = subprocess.run([sys.executable, str(HERE / "rp_batch.py"), "--jobs", str(jf),
                        "--out-dir", str(outdir)], env=env, capture_output=True, text=True)
    return r.returncode, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-500:]


def read_rows(d: Path):
    rows = {}
    for j in jobs():
        t = tag_of(j["ctrl"], j["scenario"], j["density"], j["seed"], j["window"])
        rows[t] = next(csv.DictReader(open(d / f"{t}.csv")))
        rows[t]["_greens"] = open(d / f"{t}_greens.csv").read()
    return rows


# ── A static ────────────────────────────────────────────────────────────────────
def static_check():
    res = []
    for sc in C.SCENARIOS:
        plan = C.phase_plan(sc)
        for name, (i, st) in plan["index"].items():
            moving = [k for k, c in enumerate(st) if c in "GgyY"]
            bad = [(a, b) for a, b in itertools.combinations(moving, 2) if (a, b) in rp_episode.CONFLICTS]
            trans_bad = []
            if name.startswith(("Y:", "AR:")):
                a, b = name.split(":")[1].split("->")
                ga, gb = plan["green"][a], plan["green"][b]
                for k, c in enumerate(st):
                    if name.startswith("Y:"):
                        if c == "y" and k not in ga: trans_bad.append((k, "r->y"))
                        if k in ga and k not in gb and c != "y": trans_bad.append((k, "no yellow"))
                        if k in ga and k in gb and c != "G": trans_bad.append((k, "continuing not G"))
                    else:
                        if (k in ga and k in gb) != (c == "G"): trans_bad.append((k, "all-red"))
            res.append({"scenario": sc, "phase": name, "n_moving": len(moving),
                        "conflicts": len(bad), "transition_issues": len(trans_bad)})
    return res


# ── D transition sequence + E parity negative test ──────────────────────────────
def transition_sequence_check(scenario="main", density="1x"):
    states = []
    orig = rp_episode.Collector.step

    def rec(self, t):
        orig(self, t)
        states.append(self.prev)
    rp_episode.Collector.step = rec
    try:
        row, greens, _, _ = run_one("replica:3:40", scenario, density, SEED, WIN)
    finally:
        rp_episode.Collector.step = orig
    plan = C.phase_plan(scenario)
    st_of = {n: st for n, (i, st) in plan["index"].items()}
    green_of = {plan["index"][p][1]: p for p in C.PHASES}
    # run-length encode the per-second state STRINGS (several transitions share a string,
    # e.g. the plain all-red, so names are resolved from the surrounding greens)
    seq, runs = [], []
    for st in states:
        if seq and seq[-1] == st:
            runs[-1] += 1
        else:
            seq.append(st); runs.append(1)
    bad, n_changes = [], 0
    unknown = 0
    for i, st in enumerate(seq):
        if st not in green_of:
            continue
        a = green_of[st]
        if i + 3 > len(seq) - 1:
            break                                   # episode ended during/at this transition
        n_changes += 1
        g = green_of.get(seq[i + 3])
        ok = (g is not None and seq[i + 1] == st_of[f"Y:{a}->{g}"] and runs[i + 1] == C.YELLOW_S
              and seq[i + 2] == st_of[f"AR:{a}->{g}"] and runs[i + 2] == C.ALLRED_S)
        if not ok:
            bad.append((i, a, seq[i + 1], runs[i + 1], seq[i + 2], runs[i + 2], g))
    unknown = sum(1 for st in seq if st not in green_of and st not in st_of.values())
    return {"changes_checked": n_changes, "bad": bad[:5], "n_bad": len(bad), "unknown_states": unknown}


class _Cheater(FixedTime):
    """Reads TraCI directly (forbidden) — the parity guard must flag it."""
    name = "cheater"

    def decide(self, mask, state, det):
        import traci
        traci.vehicle.getIDCount()
        return super().decide(mask, state, det)


def parity_negative_test():
    import rp_controllers
    orig = rp_controllers.build
    rp_controllers.build = lambda spec, seed=0, model=None: _Cheater()
    import rp_run
    rp_run.build = rp_controllers.build
    try:
        row, *_ = run_one("fixed", "main", "1x", SEED, WIN, guard=True)
    finally:
        rp_controllers.build = orig
        rp_run.build = orig
    return {"parity_violations": row["parity_violations"], "checked": row["parity_checked_calls"]}


# ── F mask unit tests ───────────────────────────────────────────────────────────
class _FakeDet:
    def __init__(self, detected=False, wait=0.0):
        self.d, self.w = detected, wait

    def tram_detected(self):
        return self.d

    def tram_max_wait(self):
        return self.w


def mask_unit_tests():
    plan = C.phase_plan("main")
    cases = []

    def case(name, cur, el, det, wait, relock, expect):
        s = Scheduler(plan, _FakeDet(det, wait))
        s.cur, s.elapsed, s.relock = cur, el, relock
        m = s.mask().astype(int).tolist()
        cases.append({"case": name, "mask": m, "expected": expect, "pass": m == expect})

    case("P1 at 8 s, no tram", 0, 8, False, 0, False, [1, 1, 1, 1, 0])
    case("P1 at max 55 s", 0, 55, False, 0, False, [0, 1, 1, 1, 0])
    case("P3 at max 30 s", 2, 30, False, 0, False, [1, 1, 0, 1, 0])
    case("P2 tram detected", 1, 13, True, 0, False, [1, 1, 1, 1, 1])
    case("P2 tram detected, re-lock", 1, 13, True, 0, True, [1, 1, 1, 1, 0])
    case("P4 60 s force", 3, 8, True, 60, False, [0, 0, 0, 0, 1])
    case("P4 60 s force overrides re-lock", 3, 8, True, 60, True, [0, 0, 0, 0, 1])
    case("PT 8 s tram detected", 4, 8, True, 0, False, [1, 1, 1, 1, 1])
    case("PT 8 s no tram", 4, 8, False, 0, False, [1, 1, 1, 1, 0])
    case("PT at cap 30 s, tram detected", 4, 30, True, 0, False, [1, 1, 1, 1, 0])
    case("PT at cap 30 s, force (cap absolute)", 4, 30, True, 60, False, [1, 1, 1, 1, 0])
    case("PT 13 s, force, before cap", 4, 13, True, 60, False, [0, 0, 0, 0, 1])
    return cases


def green_duration_check(rows):
    allowed = {p: set(range(C.FIRST_DECISION_S, C.MAX_GREEN[p] + 1, C.DECISION_STEP_S)) | {C.MAX_GREEN[p]}
               for p in C.PHASES}
    bad = []
    for t, r in rows.items():
        for g in csv.DictReader(r["_greens"].splitlines()):
            if g["truncated"] == "1":
                continue
            if int(g["dur"]) not in allowed[g["phase"]]:
                bad.append((t, g["phase"], g["dur"]))
    return bad


def obs_mask_agreement():
    """Random masked policy through RPEnv; compare the observation-derived mask (used in the
    DQN target) with the exact scheduler mask at every decision."""
    from rp_env import RPEnv
    from rp_controllers import RandomMasked
    out = {}
    for sc, d in (("main", "1x"), ("main", "3x")):
        env = RPEnv(sigma=1.0, train=False, scenario=sc, density=d, demand_seed=SEED, window=WIN)
        obs, _ = env.reset()
        pol = RandomMasked(7)
        n = dis = 0; lens = set(); diffs = []
        done = False
        while not done:
            lens.add(len(obs))
            exact = env.action_masks()
            om = mask_from_obs(th.tensor(obs[None, :])).numpy()[0]
            n += 1
            if not np.array_equal(om, exact):
                dis += 1
                diffs.append({"exact": exact.astype(int).tolist(), "obs": om.astype(int).tolist(),
                              "relock": env.ep.sched.relock})
            a = pol.decide(exact, env.ep.sched.state(), env.ep.det)
            obs, _, term, trunc, _ = env.step(a)
            done = term or trunc
        env.close()
        out[f"{sc}_{d}"] = {"decisions": n, "disagreements": dis, "obs_lengths": sorted(lens),
                            "all_disagreements_in_relock": all(x["relock"] for x in diffs),
                            "examples": diffs[:3]}
    return out


def fixed_imitation(batch_rows):
    """RPEnv driven by FixedTime.decide must reproduce rp_run fixed exactly."""
    from rp_env import RPEnv
    env = RPEnv(sigma=1.0, train=False, scenario="main", density="1x", demand_seed=SEED, window=WIN)
    env.reset()
    ctrl, done = FixedTime(), False
    while not done:
        a = ctrl.decide(env.action_masks(), env.ep.sched.state(), env.ep.det)
        _, _, term, trunc, info = env.step(a)
        done = term or trunc
    m = env.last_episode
    env.close()
    ref = batch_rows[tag_of("fixed", "main", "1x", SEED, WIN)]
    diffs = {k: (str(m[k]), ref[k]) for k in m if k in ref and str(m[k]) != ref[k]}
    return {"identical_fields": sum(1 for k in m if k in ref) - len(diffs), "diffs": diffs}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {}
    report["static"] = static_check()
    rc4, msg4 = run_batch(4, OUT / "batch_w4")
    rc1, msg1 = run_batch(1, OUT / "batch_w1")
    report["batch"] = {"w4": [rc4, msg4], "w1": [rc1, msg1]}
    r4, r1 = read_rows(OUT / "batch_w4"), read_rows(OUT / "batch_w1")
    report["w1_vs_w4_identical"] = {t: r4[t] == r1[t] for t in r4}
    # C in-process repeat (one per controller, main 1x)
    rep = {}
    for c in CTRLS:
        row, greens, _, _ = run_one(c, "main", "1x", SEED, WIN, guard=True)
        ref = r4[tag_of(c, "main", "1x", SEED, WIN)]
        d = {k: (str(v), ref[k]) for k, v in row.items() if str(v) != ref[k]}
        rep[c] = d
    report["repeat_diffs"] = rep
    report["transition_sequence"] = {f"{sc}_{d}": transition_sequence_check(sc, d)
                                     for sc in ("main", "sens") for d in ("1x", "3x")}
    report["parity_negative"] = parity_negative_test()
    report["mask_unit_tests"] = mask_unit_tests()
    report["green_duration_violations"] = green_duration_check(r4)
    report["obs_mask_agreement"] = obs_mask_agreement()
    report["fixed_imitation"] = fixed_imitation(r4)
    # sensitivity demand ledger
    led = list(csv.DictReader(open(rp_demand.LEDGER)))
    cnt = {}
    for x in led:
        cnt[(x["level"], x["seed"])] = cnt.get((x["level"], x["seed"]), 0) + 1
    report["uturn_removed"] = {f"{k[0]}x seed {k[1]}": v for k, v in sorted(cnt.items())}
    report["rows"] = {t: {k: v for k, v in r.items() if k != "_greens"} for t, r in r4.items()}
    json.dump(report, open(OUT / "verification.json", "w"), indent=1, default=str)
    print(json.dumps({k: v for k, v in report.items() if k not in ("rows", "static")}, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()

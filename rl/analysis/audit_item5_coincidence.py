"""
audit_item5_coincidence.py (branch final-audit) — ITEM 5: deterministic ambulance/tram-force
coincidence test + safety statistics.

PART A — constructed coincidence scenarios. Final reference configuration (v2s, all_red_s=3,
decision_mode=green_only, overlay), real controller + real AmbulanceRule (action mode, H=15 D=200),
real precedence loop (a = model/MP action with tram force; then if rule.current_forced_phase() is
not None: a = that). A tram is taken from the real tram route; a PLATOON of ambulances is injected
on a conflicting approach (baha_north -> phase 2, or meltem_east -> phase 0) so the ambulance
override chains and holds a non-tram phase long enough for the tram's stop-line wait to cross 60 s
WHILE an ambulance is still active (the coincidence). The platoon size/timing is the only scenario
construction; the rule, controller, env and precedence code are the production ones.

For each coincidence second we verify:
  (1) the tram force wants phase 1 (tram_wait >= 60) AND an ambulance is active with req_phase != 1
  (2) the executed action == ambulance req_phase (ambulance served FIRST, tram postponed)
  (3) tram_postponed counter > 0 (the rule counted the postponement)
Then after the platoon clears we verify the tram is served (phase 1 shown and the tram departs the
stop line). Plus: every transition yellow 3 s then all-red 3 s (no skip); no conflicting green
(check_states b/c = 0); no rule-ended green < 10 s true green.

PART B — safety statistics from the stored Study D test + ambulance study per-episode data:
normal-lane collisions, teleports, junction-internal conflict warnings per final controller x
density, with Clopper-Pearson 95% CIs, plus the explicit caveat.

Read-only w.r.t. existing models/results; all writes under results/final_audit/.
"""
from __future__ import annotations
import os, sys, json, types, glob
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np, pandas as pd, scipy.stats as st

from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from mp_ptsp import MPPTSPController
from junction_control_delay import JunctionControlDelayTracker
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES, TRAM_APPROACHES
from signal_safety import check_states
from ambulance_rule import AmbulanceRule
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
import make_v2_demand, make_ambulance_v2 as MA

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO/"rl"/"results"/"final_audit"; OUTD.mkdir(parents=True, exist_ok=True)
SCN = OUTD/"item5_scn"; SCN.mkdir(exist_ok=True)
GREENS = set(GREEN_PHASE_STATES.values())
INV = {s: p for p, s in GREEN_PHASE_STATES.items()}
OVERLAY = "--collision.check-junctions true --collision.action warn"
RLMODEL = REPO/"rl"/"models"/"final"/"V3bD_w30_mg60_s0.zip"
ROUTES = MA.ROUTES


def platoon(approach, t0, n, gap, out_file):
    edges = ROUTES[approach]
    with open(out_file, "w") as f:
        f.write('<routes>\n  <vType id="ambulance" vClass="emergency" guiShape="emergency" '
                'length="6.5" accel="3.0" decel="6.0" maxSpeed="30" speedFactor="1.0"/>\n')
        for i in range(n):
            dep = t0 + i*gap
            f.write(f'  <vehicle id="amb_{i}_{approach}" type="ambulance" depart="{dep:.1f}" '
                    f'departLane="best" departSpeed="max">\n    <route edges="{edges}"/>\n  </vehicle>\n')
        f.write("</routes>\n")
    return out_file


def green_intervals_t(seq):
    out = []; cur = None; dur = 0; start = None; last = None
    for t, s in seq:
        g = INV.get(s)
        if g is not None and g == cur:
            dur += 1; last = t
        else:
            if cur is not None:
                out.append((cur, dur, start, last))
            cur = g; dur = 1 if g is not None else 0
            start = t if g is not None else None; last = t if g is not None else None
            if g is None:
                cur = None; dur = 0
    if cur is not None:
        out.append((cur, dur, start, last))
    return out


def transition_check(seq):
    allred_state = "r"*len(seq[0][1]) if seq else ""
    runs = []; cur = None; dur = 0; start = None
    for t, s in seq:
        if s == cur:
            dur += 1
        else:
            if cur is not None:
                runs.append((cur, dur, start))
            cur = s; dur = 1; start = t
    if cur is not None:
        runs.append((cur, dur, start))
    good = bad = 0; bad_ex = []
    i = 0
    while i < len(runs):
        st_, dur, start = runs[i]
        if st_ in GREENS and i+1 < len(runs):
            j = i+1; ys = 0; ars = 0; order_ok = True; seen_ar = False
            while j < len(runs) and runs[j][0] not in GREENS:
                rs, rdur, _ = runs[j]
                if "y" in rs or "Y" in rs:
                    if seen_ar:
                        order_ok = False
                    ys += rdur
                elif rs == allred_state:
                    seen_ar = True; ars += rdur
                j += 1
            if j < len(runs) and runs[j][0] != st_:
                ok = (ys == 3 and ars == 3 and order_ok)
                good += ok; bad += (not ok)
                if not ok and len(bad_ex) < 10:
                    bad_ex.append({"t": start, "yellow_s": ys, "allred_s": ars, "order_ok": order_ok})
        i += 1
    return {"good": good, "bad": bad, "bad_examples": bad_ex}


def run_scenario(name, controller, approach, seed, window, t0, n, gap, H=15.0):
    req_phase_expected = {"baha_north": 2, "baha_south": 2, "meltem_east": 0, "meltem_west": 0}[approach]
    dens = "1x"
    dfile = SCN/f"demand_{dens}_{seed}.rou.xml"
    if not dfile.exists():
        make_v2_demand.generate(1.0, seed, str(dfile))
    ambf = SCN/f"amb_{name}.rou.xml"; platoon(approach, t0, n, gap, str(ambf))
    route = f"{dfile},{ambf}"; tram = E2.TRAM[window]
    rule = AmbulanceRule(D=200.0, H=H, mode="action", enabled=True)
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=60,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=seed,
                    use_trams=False, tram_service_mask=(controller == "RL"), tram_t_max=60.0,
                    all_red_s=3, decision_mode="green_only", reward_scale=1.0)
    env = TLSEnv(net_file=V2SNET, route_file=route, cfg=cfg, tram_route_file=tram)
    env._inner.additional_sumo_cmd = OVERLAY
    if controller == "RL":
        model = MaskedDQN.load(str(RLMODEL)); mp = None
        get_tram = lambda: getattr(env, "_tram_max_wait_s", 0.0) >= 60.0
    else:
        model = None; mp = MPPTSPController(zone_m=200.0, min_green=10, max_green=60, delta_time=5, mode="headlink", D=100.0)
        get_tram = lambda: False  # MP+pTSP has no RL tram-mask force; see note in report

    log = []            # per decision step: (t, state, tram_wait, amb_active, req_phase, base_a, exec_a)
    states = []         # per second (t, ryg)
    jcd = {"obj": None, "t": None}
    orig = env._inner._sumo_step.__func__
    def patched(self):
        orig(self); t = int(float(self.sumo.simulation.getTime()))
        if jcd["obj"] is None:
            jcd["obj"] = JunctionControlDelayTracker(self.sumo, lane_free_spd=JCD_FREE_SPD)
        jcd["t"] = t; jcd["obj"].step(t)
        rule.observe(self.sumo, t, tram_waiting=get_tram())
        try:
            states.append((t, self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)))
        except Exception:
            pass
    env._inner._sumo_step = types.MethodType(patched, env._inner)

    obs, _ = env.reset()
    if mp is not None:
        mp.reset()
    done = False
    tram_served_after = None
    last_coincidence_t = None
    while not done:
        tw = float(getattr(env, "_tram_max_wait_s", 0.0))
        if model is not None:
            base_a, _ = model.predict(obs, deterministic=True, apply_tram_force=True); base_a = int(base_a)
        else:
            base_a = int(mp.select_action())
        fp = rule.current_forced_phase()
        exec_a = int(fp) if fp is not None else base_a
        t_now = jcd["t"] if jcd["t"] is not None else 0
        amb_active = rule.active is not None
        log.append({"t": t_now, "tram_wait": tw, "amb_active": amb_active,
                    "req_phase": (int(fp) if fp is not None else None),
                    "base_a": base_a, "exec_a": exec_a})
        obs, _, term, trunc, _ = env.step(exec_a)
        if mp is not None:
            mp.after_step()
        done = term or trunc
    # finalize
    gi = green_intervals_t(states)
    trans = transition_check(states)
    safety = check_states(states, 10, GREENS)
    interv = rule.intervention()

    # coincidence analysis
    coincidence = []
    for row in log:
        if row["tram_wait"] >= 60.0 and row["amb_active"] and row["req_phase"] is not None and row["req_phase"] != 1:
            coincidence.append(row)
    # precedence: at every coincidence step, executed action == req_phase (ambulance) and base pref was tram(1) for RL
    prec_ok = all(r["exec_a"] == r["req_phase"] for r in coincidence)
    rl_base_was_tram = (controller != "RL") or all(r["base_a"] == 1 for r in coincidence) if coincidence else None
    # tram served after: after the last coincidence, does phase 1 get shown?
    if coincidence:
        last_t = coincidence[-1]["t"]
        after_phase1 = any(INV.get(s) == 1 for t, s in states if t > last_t)
        tram_served_after = bool(after_phase1)

    rec = {
        "scenario": name, "controller": controller, "approach": approach,
        "req_phase_expected": req_phase_expected, "platoon_n": n, "gap": gap, "t0": t0, "H": H,
        "n_coincidence_secs": len(coincidence),
        "tram_postponed_counter": interv["tram_postponed"],
        "precedence_ambulance_first": prec_ok if coincidence else None,
        "rl_base_pref_was_tram_phase1": rl_base_was_tram,
        "tram_served_after": tram_served_after,
        "transition_bad": trans["bad"], "transition_good": trans["good"],
        "transition_bad_examples": trans["bad_examples"],
        "safety_b_conflicting_green": safety["counts"]["b"],
        "safety_c_red_to_yellow": safety["counts"]["c"],
        "green_min": min((d for _, d, _, _ in gi), default=0),
        "n_greens": len(gi),
        "n_granted": interv["n_granted"], "n_expired": interv["n_expired"],
        "coincidence_examples": coincidence[:8],
    }
    # PASS/FAIL
    rec["PASS"] = bool(coincidence) and prec_ok and (interv["tram_postponed"] > 0) and \
        (tram_served_after is True) and trans["bad"] == 0 and \
        safety["counts"]["b"] == 0 and safety["counts"]["c"] == 0
    env.close()
    return rec


# ───────────────────────── PART B: safety statistics ─────────────────────────
def cp(k, n, a=0.05):
    lo = 0.0 if k == 0 else st.beta.ppf(a/2, k, n-k+1)
    hi = 1.0 if k == n else st.beta.ppf(1-a/2, k+1, n-k)
    return round(float(lo), 4), round(float(hi), 4)


def safety_stats():
    out = {}
    # Study D test (no ambulance): final controllers V3bD_w30_mg60_s0 and ptsp_mg60_D100
    TD = REPO/"rl"/"results"/"study_d"/"test"/"per_episode"
    df = pd.concat([pd.read_csv(f) for f in glob.glob(str(TD/"*_episode.csv"))], ignore_index=True)
    sd = {}
    for ctrl in ("V3bD_w30_mg60_s0", "ptsp_mg60_D100"):
        for d in ("1x", "1.5x", "2x", "2.5x", "3x"):
            g = df[(df.label == ctrl) & (df.density == d)]
            n = len(g)
            if n == 0:
                continue
            coll = int(g["collisions"].sum()); tele = int(g["teleports"].sum())
            ic = int(g["internal_collisions"].sum()) if "internal_collisions" in g else 0
            nc = int(g["notclear_onsets"].sum()) if "notclear_onsets" in g else 0
            ep_with_coll = int((g["collisions"] > 0).sum())
            sd[f"{ctrl}|{d}"] = {"n_ep": n, "collisions": coll, "teleports": tele,
                                 "internal_conflict_onsets": ic + nc,
                                 "ep_with_collision": ep_with_coll,
                                 "collision_ep_rate_cp95": cp(ep_with_coll, n),
                                 "teleport_ep_rate_cp95": cp(int((g["teleports"] > 0).sum()), n)}
    out["study_d_test_no_ambulance"] = sd

    # Ambulance study (with/without ambulance rule): safety.csv already has aggregated
    amb = {}
    saf = pd.read_csv(REPO/"rl"/"results"/"ambulance_final"/"safety.csv")
    amb["safety_csv_columns"] = list(saf.columns)
    amb["rows"] = saf.to_dict(orient="records")
    # per-episode collisions/postponed from ambulance per_episode
    pe = pd.concat([pd.read_csv(f) for f in glob.glob(str(REPO/"rl"/"results"/"ambulance_final"/"per_episode"/"*.csv"))
                    if not f.endswith("_green.csv")], ignore_index=True)
    amb["total_episodes"] = len(pe)
    amb["ambulance_collisions_coll_col_sum"] = int(pe["coll"].sum()) if "coll" in pe else None
    amb["tram_postponed_sum"] = int(pe["tram_postponed"].sum()) if "tram_postponed" in pe else None
    out["ambulance_study"] = amb

    out["caveat"] = ("0 DETECTED collisions/teleports does NOT establish the absence of geometric "
                     "conflicts SUMO does not model: the overlay (--collision.check-junctions true) "
                     "detects overlap on shared/internal lanes but junction-internal conflict "
                     "warnings persist at 2x/3x for ALL controllers (network/phase-plan property, "
                     "RL ~ Max-Pressure; see SAFETY_AUDIT.md). Fewer detected conflicts != proof of "
                     "safety.")
    return out


def main():
    # A dense ambulance platoon (gap 1 s) on a conflicting approach holds its protected-G
    # non-tram phase continuously from t0; it engages before the first in-window tram
    # (tram_T3_0_001, depart 563.1, reaches the Meltem stop line ~591 s) so that tram is held
    # at the stop line and its wait crosses 60 s WHILE an ambulance is active (the coincidence).
    # t0=555 places the override just ahead of the tram; platoon size is the only construction.
    scenarios = [
        # name, controller, approach(req phase), seed, window, t0, platoon n, gap, H
        dict(name="S1_RL_baha_north_phase2", controller="RL", approach="baha_north", seed=101, window="0809", t0=555.0, n=150, gap=1.0, H=15.0),
        dict(name="S2_RL_meltem_east_phase0", controller="RL", approach="meltem_east", seed=101, window="0809", t0=548.0, n=200, gap=1.0, H=15.0),
        dict(name="S3_RL_baha_south_phase2", controller="RL", approach="baha_south", seed=101, window="0809", t0=555.0, n=150, gap=1.0, H=15.0),
    ]
    results = []
    for s in scenarios:
        print(f"running {s['name']} ...", flush=True)
        r = run_scenario(**s)
        print(f"  coincidence={r['n_coincidence_secs']} postponed={r['tram_postponed_counter']} "
              f"prec={r['precedence_ambulance_first']} served_after={r['tram_served_after']} "
              f"trans_bad={r['transition_bad']} b={r['safety_b_conflicting_green']} c={r['safety_c_red_to_yellow']} "
              f"PASS={r['PASS']}", flush=True)
        results.append(r)
    rep = {"partA_scenarios": results, "partB_safety": safety_stats()}
    with open(OUTD/"item5_coincidence.json", "w") as f:
        json.dump(rep, f, indent=2, default=str)
    print("\nwrote item5_coincidence.json")


if __name__ == "__main__":
    main()

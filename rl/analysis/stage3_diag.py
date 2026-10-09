"""
stage3_diag.py (branch v2-junction-only) — DIAGNOSIS of V3mg60 seed-1/seed-2 results.
Read-only analysis: loads existing checkpoints + CSVs, runs single validation episodes
with per-decision logging. Does NOT retrain, change models/protocols/selection/results.

Tasks (see rl/results/stage3_diag.md):
  2  reward/TD-loss in 20-episode blocks; validation car E3 of all 20 ckpts (+ ties).
  3  per-selected-ckpt (and s1/s2 last ckpt) instrumented 2x/seed101/0809 episode:
     action shares, mask-forced/override shares, green durations per phase, phase shares,
     Q-values for 5 sampled states; whether the net's choice ever changes the outcome.
  4  same Task-3 quantities for the two LEARNED runs V3mg60_s0 and V3mg40_s0 (comparison).

Usage: python analysis/stage3_diag.py        (writes rl/results/stage3_diag.md tables to stdout)
"""
from __future__ import annotations
import os, sys, json, types
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import numpy as np
import pandas as pd
import torch as th

import evaluation as ev
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from masked_dqn import (MaskedDQN, _mask_from_obs, OBS_PHASE_SLICE, OBS_MIN_GREEN,
                        OBS_TIME_NORM, OBS_TRAM_WAIT, OBS_V2_SIZE, PHASE_TRAM, N_PHASES)
from env_config import EnvConfig
from tls_env import TLSEnv
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES

REPO = Path(__file__).resolve().parents[2]
VAL = REPO / "rl" / "results" / "stage3" / "val_demand" / "val_2x_101.rou.xml"
RUNS = {  # label: (ckpt_path, max_green)
    "V3mg60_s0 (sel ck40000)": ("models/stage3/V3mg60_s0/ck_40000_steps.zip", 60),
    "V3mg60_s1 (sel ck10000)": ("models/stage3/V3mg60_s1/ck_10000_steps.zip", 60),
    "V3mg60_s2 (sel ck10000)": ("models/stage3/V3mg60_s2/ck_10000_steps.zip", 60),
    "V3mg40_s0 (sel ck40000)": ("models/stage3/V3mg40_s0/ck_40000_steps.zip", 40),
    "V3mg40_s1 (sel ck130000)": ("models/stage3/V3mg40_s1/ck_130000_steps.zip", 40),
    "V3mg40_s2 (sel ck160000)": ("models/stage3/V3mg40_s2/ck_160000_steps.zip", 40),
    "V3mg60_s1 (last ck200000)": ("models/stage3/V3mg60_s1/ck_200000_steps.zip", 60),
    "V3mg60_s2 (last ck200000)": ("models/stage3/V3mg60_s2/ck_200000_steps.zip", 60),
}


def run_instrumented(ckpt, max_green):
    """Replicate the selection env (sumo/v2s, 2x/seed101/0809, mask active) with
    per-decision logging. Returns a dict of diagnostics."""
    model = MaskedDQN.load(str(REPO / "rl" / ckpt))
    tram_route = E2.TRAM["0809"]
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=max_green, min_green=10, yellow_time=3, delta_time=5,
                    sim_seconds=3600, sumo_seed=101, use_trams=False,
                    tram_service_mask=True, tram_t_max=60.0)
    env = TLSEnv(net_file=V2SNET, route_file=str(VAL), cfg=cfg, tram_route_file=tram_route)
    inner = env._inner

    # phase-second + green-run tracking
    phase_secs = {0: 0, 1: 0, 2: 0}
    green_runs = {0: [], 1: [], 2: []}   # list of green-run lengths (s) per phase
    cur = {"ph": None, "len": 0}
    orig = inner._sumo_step.__func__

    def _patched(self):
        orig(self)
        try:
            st = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        except Exception:
            return
        idx = next((i for i, p in GREEN_PHASE_STATES.items() if st == p), None)
        if idx is not None:
            phase_secs[idx] += 1
            if cur["ph"] == idx:
                cur["len"] += 1
            else:
                if cur["ph"] is not None and cur["len"] > 0:
                    green_runs[cur["ph"]].append(cur["len"])
                cur["ph"] = idx; cur["len"] = 1
    inner._sumo_step = types.MethodType(_patched, inner)

    obs, _ = env.reset()
    recs = []
    done = False
    while not done:
        ot = th.tensor(np.asarray(obs)[None, :], dtype=th.float32)
        with th.no_grad():
            q = model.q_net(ot)[0].cpu().numpy()
        raw_argmax = int(np.argmax(q))               # unmasked network preference
        mask = _mask_from_obs(ot, apply_tram_force=True)[0].cpu().numpy()
        qm = q.copy(); qm[mask < 0.5] = -np.inf
        action = int(np.argmax(qm))                  # what predict() returns
        cur_ph = int(np.argmax(np.asarray(obs)[OBS_PHASE_SLICE]))
        min_ok = float(np.asarray(obs)[OBS_MIN_GREEN]) > 0.5
        exhausted = float(np.asarray(obs)[OBS_TIME_NORM]) >= 1.0
        tram_forced = (len(obs) > OBS_V2_SIZE and float(np.asarray(obs)[OBS_TRAM_WAIT]) >= 1.0 and min_ok)
        nvalid = int((mask >= 0.5).sum())
        if tram_forced:            cat = "tram-forced"
        elif not min_ok:           cat = "min-green-forced"
        elif exhausted:            cat = "max-green (current blocked)"
        else:                      cat = "free (all valid)"
        recs.append(dict(cur_ph=cur_ph, raw=raw_argmax, action=action, nvalid=nvalid,
                         cat=cat, stayed=int(action == cur_ph),
                         net_mattered=int(nvalid >= 2 and mask[raw_argmax] >= 0.5),
                         overridden=int(mask[raw_argmax] < 0.5),
                         q0=q[0], q1=q[1], q2=q[2]))
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc
    # flush last green run
    if cur["ph"] is not None and cur["len"] > 0:
        green_runs[cur["ph"]].append(cur["len"])
    try: env.close()
    except Exception: pass

    df = pd.DataFrame(recs); n = len(df)
    gtot = sum(phase_secs.values()) or 1
    out = dict(
        n_dec=n,
        act_share={a: round(100 * (df.action == a).mean(), 1) for a in range(N_PHASES)},
        raw_share={a: round(100 * (df.raw == a).mean(), 1) for a in range(N_PHASES)},
        cat_share={c: round(100 * (df.cat == c).mean(), 1) for c in df.cat.unique()},
        pct_forced=round(100 * (df.nvalid == 1).mean(), 1),
        pct_overridden=round(100 * df.overridden.mean(), 1),
        pct_net_mattered=round(100 * df.net_mattered.mean(), 1),
        n_multi=int((df.nvalid >= 2).sum()),
        # among multi-valid decisions: did the net ever pick a non-stay (voluntary switch)?
        multi_voluntary_switch=int(((df.nvalid >= 2) & (df.action != df.cur_ph)).sum()),
        phase_share={i: round(100 * phase_secs[i] / gtot, 1) for i in range(N_PHASES)},
        green_mean={i: (round(np.mean(green_runs[i]), 1) if green_runs[i] else 0.0) for i in range(N_PHASES)},
        green_max={i: (int(np.max(green_runs[i])) if green_runs[i] else 0) for i in range(N_PHASES)},
        phase_secs=dict(phase_secs),
    )
    # 5 sampled states: evenly spaced among FREE decisions (fallback: all decisions)
    free = df[df.cat == "free (all valid)"]
    samp = free if len(free) >= 5 else df
    idxs = np.linspace(0, len(samp) - 1, 5).astype(int)
    out["samples"] = [dict(dec=int(samp.index[i]), cur_ph=int(samp.iloc[i].cur_ph),
                           q=[round(float(samp.iloc[i].q0), 3), round(float(samp.iloc[i].q1), 3),
                              round(float(samp.iloc[i].q2), 3)],
                           raw=int(samp.iloc[i].raw), action=int(samp.iloc[i].action))
                      for i in idxs]
    return out


def task2():
    print("## TASK 2 — reward / TD-loss in 20-episode blocks; validation E3 per checkpoint\n")
    print("### Reward & TD-loss by 20-episode block (provenance: rl/results/stage3_<run>_train.csv)\n")
    for run in ["V3mg60_s0","V3mg60_s1","V3mg60_s2","V3mg40_s0","V3mg40_s1","V3mg40_s2"]:
        df = pd.read_csv(REPO / "rl" / "results" / f"stage3_{run}_train.csv")
        tl = df.td_loss.copy()
        tl = tl.where(tl < 1e6)  # drop the ep1 no-loss artifact
        print(f"**{run}** ({len(df)} episodes)\n")
        print("| block (ep) | mean reward | mean TD loss |")
        print("|---|---|---|")
        for b in range(0, len(df), 20):
            s = df.iloc[b:b+20]
            tlb = tl.iloc[b:b+20].dropna()
            print(f"| {b+1}-{min(b+20,len(df))} | {s.ep_reward.mean():.0f} | "
                  f"{tlb.mean():.2f} |" if len(tlb) else
                  f"| {b+1}-{min(b+20,len(df))} | {s.ep_reward.mean():.0f} | - |")
        print()
    print("### Validation car E3 of all 20 checkpoints (provenance: rl/results/stage3_val_<run>.csv)\n")
    for run in ["V3mg60_s0","V3mg60_s1","V3mg60_s2","V3mg40_s0","V3mg40_s1","V3mg40_s2"]:
        df = pd.read_csv(REPO / "rl" / "results" / f"stage3_val_{run}.csv")
        agg = df.groupby("ckpt").agg(e3=("car_e3","mean"), grid=("gridlock","sum")).reset_index().sort_values("ckpt")
        # mark ties on rounded e3 among zero-gridlock
        zg = agg[agg.grid == 0]
        vc = zg.e3.round(3).value_counts()
        tievals = set(vc[vc > 1].index)
        print(f"**{run}**  (zero-gridlock ckpts tie-marked †)\n")
        print("| ckpt | val car E3 | gridlock |")
        print("|---|---|---|")
        for _, r in agg.iterrows():
            tie = " †" if (r.grid == 0 and round(r.e3,3) in tievals) else ""
            print(f"| {int(r.ckpt)} | {r.e3:.3f}{tie} | {int(r.grid)} |")
        if tievals:
            print(f"\n(† tied value(s): {sorted(round(v,3) for v in tievals)} — "
                  f"selection takes the lowest-step tied ckpt.)")
        print()


def task34():
    print("## TASK 3 & 4 — policy behaviour (instrumented 2x / seed 101 / 08:00 episode)\n")
    print("Provenance: each row = one episode on sumo/v2s/osm.net.xml.gz with demand "
          "`rl/results/stage3/val_demand/val_2x_101.rou.xml`, cut T3 trams "
          "(`sumo/v2/v2.tram.0809.rou.xml`), mask active, tram_force on, E3 override — "
          "identical setup to selection. Run by rl/analysis/stage3_diag.py.\n")
    rows = []
    for label, (ck, mg) in RUNS.items():
        r = run_instrumented(ck, mg)
        rows.append((label, r))
        print(f"### {label}  (max_green={mg})\n")
        print(f"- decisions: {r['n_dec']}; of which multi-valid (net *could* matter): "
              f"{r['n_multi']}")
        print(f"- action share (network's masked choice): ph0 {r['act_share'][0]}%  "
              f"ph1 {r['act_share'][1]}%  ph2 {r['act_share'][2]}%")
        print(f"- raw (UNMASKED) argmax share: ph0 {r['raw_share'][0]}%  "
              f"ph1 {r['raw_share'][1]}%  ph2 {r['raw_share'][2]}%")
        print(f"- mask category share: " + "  ".join(f"{k} {v}%" for k,v in r['cat_share'].items()))
        print(f"- decisions fully forced (1 valid action): {r['pct_forced']}%; "
              f"net's raw choice overridden by mask: {r['pct_overridden']}%; "
              f"decisions where net choice was free to matter (>=2 valid & raw valid): "
              f"{r['pct_net_mattered']}%")
        print(f"- voluntary switches (multi-valid decision where action != current phase): "
              f"{r['multi_voluntary_switch']} of {r['n_multi']} multi-valid")
        print(f"- phase share (green-seconds): ph0 {r['phase_share'][0]}%  "
              f"ph1 {r['phase_share'][1]}%  ph2 {r['phase_share'][2]}%")
        print(f"- mean green duration (s): ph0 {r['green_mean'][0]}  ph1 {r['green_mean'][1]}  "
              f"ph2 {r['green_mean'][2]};  max: ph0 {r['green_max'][0]}  ph1 {r['green_max'][1]}  "
              f"ph2 {r['green_max'][2]}")
        print(f"- 5 sampled states (Q = [ph0,ph1,ph2], cur = current phase):")
        for s in r["samples"]:
            print(f"    - dec {s['dec']}: cur={s['cur_ph']}  Q={s['q']}  "
                  f"raw_argmax={s['raw']}  action={s['action']}")
        print()
    return rows


def main():
    print("<!-- generated by rl/analysis/stage3_diag.py -->\n")
    task2()
    task34()


if __name__ == "__main__":
    main()

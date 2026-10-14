# All-red clearance sensitivity test — Pre-registration (branch `allred`)

Frozen and committed **before any test-seed run or controller comparison**. Branch only; **not
merged.** No retraining; no change to any existing result, controller, phase plan default, or
the SUMO options used by the experiments. Golden (821/20.65/8.73, all_red_s=0) PASS before and
after. Follows CLAUDE.md provenance and metric policy.

## Motivation

`rl/results/safety_audit/SAFETY_AUDIT.md` found hidden junction-internal conflicts (dominant
left-turn pair 2–9) and that the junction is frequently **not cleared at green onset** at 2x/3x,
because the generated phase plan has **no all-red clearance** (yellow 3 s → next green directly).
This test asks: do the earlier head-to-head verdicts survive when a geometry-derived all-red
clearance interval is inserted, evaluating V3bmg60_s0 **zero-shot**?

## Step 0 — all-red duration from geometry (read-only)

ITE clearance per transition `r = (W + L) / v`, W = longest junction-internal path length of any
clearing movement that **conflicts** (net `<request>` foes table) with a starting movement;
L = 5.0 m (veh_passenger has no `length` attr → SUMO default); v = 13.89 m/s (v2s urban limit).
Internal-path lengths from the net via lane chains (`sumo/v2s/osm.net.xml.gz`).

| transition | clearing∩foe-of-start links | W_max (m) | r=(W+L)/v (s) | ⌈r⌉ |
|---|---|---|---|---|
| 0→1 | 5,6,7,8,9,16,17,18,19 | 32.10 | 2.67 | 3 |
| 0→2 | 4,5,6,7,8,9,15,16,17,18,19 | 32.10 | 2.67 | 3 |
| 1→0 | 0,3,10,11,14,20 | 24.02 | 2.09 | 3 |
| 1→2 | 4,10,15,20 | 24.02 | 2.09 | 3 |
| 2→0 | 0,1,2,3,11,12,13,14 | 34.35 | 2.83 | 3 |
| 2→1 | 1,2,12,13 | 34.35 | 2.83 | 3 |

(Per-link internal-path lengths incl. link 2 = 31.58 m, link 9 = 18.63 m, link 12 = 34.35 m.)
**The single value used is the maximum over transitions, applied uniformly to every transition:
all_red_s = 3 s.** Read-only note: all 21 TLS connections have `keepClear=1` (default) and
`--ignore-junction-blocker=-1` (default, never ignore); **neither is changed.**

## Step 1 — implementation + tests

`run_episode(all_red_s=…)` (default 0 → byte-identical, golden PASS). When >0, a per-instance
monkeypatch of the sumo-rl `TrafficSignal` inserts all_red_s s of all-red (every link `r`) after
each 3 s yellow, before the next green, for every sumo-rl-driven controller (RL env, MP, MP+TSP,
MP+pTSP; the ambulance rule is out of scope). **All-red counts as neither green nor yellow:** the
RYG is all-`r`, which matches no `GREEN_PHASE_STATES` entry, so the project `MaxGreenEnforcer`
treats it exactly as it treats yellow — the green timer is not advanced and the RL observation
one-hot/`time_in_phase_norm` retains the last green (same convention as yellow). min_green (10),
max_green (40/60), the tram 60 s force and the 5 s decision interval are unchanged. V3bmg60_s0 is
evaluated **zero-shot** (29-dim obs; no retraining). Unit tests (`rl/analysis/test_all_red.py`,
validation seed 101): yellow 3 s + all-red 3 s on every green onset (never skipped); no
conflicting green (every frame a defined green/yellow/all-red; `check_states` b=c=0 — its a/d
counts are the expected all-red-frame artifacts, as `check_states` is the unmodified audit code);
no all-red when off (+ check_states==0 off); tram phase served with all-red transitions; MP+pTSP
check-in/check-out + max_green bound preserved — **ALL PASS**. Detection-overlay dynamics-identity
with all_red_s=3 (`--collision.check-junctions true --collision.action warn`): **PASS** (identical
car_e3/tram_delay/arrived on seed 101).

## Scope statement

Zero-shot evaluation of V3bmg60_s0 under all-red tests the **robustness of the earlier verdicts**
in the modified phase plan. It does **not** establish whether RL would be the best controller if
**trained** under all-red.

## Design

Fresh seeds **5001–5020** (verified unused across protocols, demand files, result CSV seed
columns, and training/eval configs; prior seeds 42–51, 101/102, 1001–1020, 2001–2020, 3001–3020,
500000–500004). Same windows (0809, 1700) and episode design as PROTOCOL_PTSP.md; densities
**1x, 1.5x, 2x, 2.5x**; both windows; paired (same generated demand file per seed/window/level).
All controllers run **with all-red = 3 s**, the detection overlay, and event logging.

**Controllers:** V3bmg60_s0 (RL, zero-shot), MP+pTSP mg60 (D50 — the PTSP-selected D, **no
re-selection**), MP+TSP mg60, plain MP headlink mg60.

## Primary question S1 (only at 1.5x and 2x)

Each dominance condition reported **separately** as PASS/FAIL with numbers; a combined label
never replaces the per-condition results. Paired over matched (seed, window), 40 pairs/cell.
- **(a) V3bmg60_s0 dominates MP+TSP mg60** (TSP-test H1 definition).
- **(b) MP+pTSP mg60 dominates V3bmg60_s0** (PTSP-test H1-reverse definition).
- Dominance = C1 ∧ C2 ∧ C3: **C1** car-E3 paired 95% CI upper bound < +0.5 s; **C2** tram paired
  95% CI upper bound < 0; **C3** gridlock count of A ≤ B. Report each, then "reproduced" /
  "not reproduced" vs the no-all-red result.

**1x and 2.5x:** descriptive only, same table format, no confirmatory conclusions.

## Secondary (descriptive)

Per controller × density: hidden junction-internal collision warnings and
not-cleared-at-green-onset counts (shown next to the no-all-red SAFETY_AUDIT values — different
seeds, descriptive), using exactly the audit code/definitions (for all-red, "green onset" = the
first green step after the all-red); phase switches per episode; car E3 and tram delay vs the
earlier no-all-red tests (descriptive). Gridlock with exact Clopper–Pearson 95% CI.

## Interpretation rules (fixed now)

- If **S1 is reproduced at both densities** (both items, all stated conditions), the earlier
  verdicts are **robust to adding all-red under zero-shot evaluation**.
- If **any item is not reproduced**, report exactly which condition (C1/C2/C3) changed, and state
  that the earlier verdicts **must not be presented as valid for an all-red phase plan without
  re-running the chain (including retraining)**.
- Lower conflict counts under all-red are reported as **reduced detected conflicts only**, not as
  proof that junction safety issues are resolved.

## Outputs

New files only: `rl/results/allred/{per_episode.csv, summary.csv, paired_diffs.csv, safety.csv,
switches.csv}`; a RESULTS.md "All-red sensitivity" section; CLAUDE.md "Current state" update;
copies of summary/paired_diffs/safety + this protocol into `rl/results/share/`.

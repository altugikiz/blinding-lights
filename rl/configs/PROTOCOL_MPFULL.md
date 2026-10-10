# MP-full baseline evaluation — Pre-registration (branch `v2-junction-only`)

Frozen before the run. Branch only; **NOT merged to main.** No training. Follows the CLAUDE.md
metric policy and provenance rules.

## Purpose

Evaluate the full Max-Pressure baseline (**MP-full**) implied by PressLight Def 5.3, to sit
alongside the existing headlink Max-Pressure in the all-stages single-junction comparison.

## Controller

**MP-full** = `MaxPressureController(mode="full")` → `pressure.mp_full_phase_scores`
(`rl/pressure.py`). At each decision, for each green phase the score is the **raw** sum over
the movements that phase gives green of `q_in,m − q_out,m`, where `q_in,m` is the route-split
count of vehicles within 200 m upstream whose next TLS link is m (exact on shared lanes, via
`getNextTLS`/route; verified in the stage-5 analysis) and `q_out,m` is the count within 200 m
downstream on movement m's outgoing lane (PressLight Def 5.3, p.5: `θ(Ã,X)=Σ_{a(l,m)=1} w̃(l,m)`,
`w̃=x(l)−x(m)`, pick argmax). Same **min green 10 s, max green 40 and 60 s, yellow 3 s,
decision interval 5 s** and the same min/max-green mask as the existing Max-Pressure; ties
broken by lower phase index. Trams are included via their own movements (links 10, 20); there
is no tram-service forcing for a Max-Pressure baseline (as for headlink Max-Pressure).

The existing **headlink Max-Pressure** (`mode="headlink"`, v2net_c results) is unchanged and
reported alongside; nothing in it is modified.

## Environment / demand / grid (identical to PROTOCOL_V2NET_C.md)

Network `sumo/v2s/osm.net.xml.gz`; generated demand (the v2net_b files); cut T3 trams; E3
free-flow override (`JCD_FREE_SPD`). Levels **1x, 1.5x, 2x, 2.5x, 3x**; **10 evaluation seeds
42–51** (SUMO seed = demand seed); both windows **08:00–09:00** and **17:00–18:00**; paired
design (every controller sees the same demand file per (seed, window)). 2 variants × 5 levels ×
10 seeds × 2 windows = 200 episodes.

## Metrics / comparison

Primary car **E3** and **tram delay**; secondary total-delay decomposition, teleports,
collisions, per-link signal safety, gridlock share (arrived cars < 90 % of the file's
scheduled). Means with 95 % CI; **paired differences** (same seed+window) with 95 % t-CI:
**MP-full vs the existing headlink Max-Pressure of the same max green** (mg40 vs mg40, mg60 vs
mg60), for car E3 and tram delay; gridlock counts per cell. Reported with all episodes and with
gridlocked episodes excluded.

## Pre-run verification (before the full run)

On 20 sampled steps of one 2x / seed-101 / 08:00 episode: (a) confirm MP-full's chosen phase
equals the argmax of its logged scores among the valid (unmasked) phases; (b) report how often
MP-full and headlink Max-Pressure would choose a different phase from the same state.

## Outputs

Raw per-episode CSVs `rl/results/mpfull/` (gitignored); tracked summary
`rl/results/mpfull_summary.csv`. Golden regression on the original net: unchanged.

## Status

Turning shares synthetic (PROVISIONAL); random uniform arrivals a modelling assumption. MP-full
is a baseline (no model). All single-junction stages (3, 3b, 4, 5) are reported together; none
is selected post hoc.

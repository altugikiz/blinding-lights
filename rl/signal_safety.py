"""
signal_safety.py — per-link traffic-signal safety check over a recorded state
sequence.

This replaces the earlier whole-state (run-length) check, which collapsed the signal
into runs of identical whole-state strings and accepted any state containing a 'y'. That
could not see a single link dropping 'G'/'g'→'r' inside a transition state (the bug the
replay integrity check caught). This module compares EACH link's character between
consecutive 1 s frames.

Checks (per link, over frames = list of (time_seconds, ryg_state_string)):
  a  a link goes 'G'/'g' → 'r' between two 1 s-apart frames with no intervening 'y'
     (i.e. a green dropped to red without a yellow transition)
  b  a green state run shorter than `min_green` seconds is cut to a DIFFERENT green
  c  a link goes 'r' → 'y'/'Y' (yellow shown on a movement that was red)
  d  a state that is neither a defined green nor a yellow (no 'y' present)

`min_green` is the controller's own minimum green (10 s for the RL/Max-Pressure masked
envs; the SUMO actuated y3s program's smallest green minDur is 5 s). `greens` is the set
of the junction's defined green state strings.
"""
from __future__ import annotations


def _runs(seq):
    out = []
    for s in seq:
        if out and out[-1][0] == s:
            out[-1][1] += 1
        else:
            out.append([s, 1])
    return out


def check_states(frames, min_green, greens):
    """Return a dict of violation lists (a,b,c,d) and their counts."""
    greens = set(greens)
    va, vb, vc, vd = [], [], [], []
    for i in range(1, len(frames)):
        tp, sp = frames[i - 1]
        t, s = frames[i]
        if t - tp == 1:
            for pos in range(len(s)):
                pc, cc = sp[pos], s[pos]
                if pc in "Gg" and cc == "r":
                    va.append((t, pos))
                if pc == "r" and cc in "yY":
                    vc.append((t, pos))
        if s not in greens and "y" not in s:
            vd.append((t, s))
    states = [s for _, s in frames]
    times = [t for t, _ in frames]
    rr = _runs(states)
    starts, idx = [], 0
    for s, n in rr:
        starts.append(times[idx]); idx += n
    for i, (s, n) in enumerate(rr):
        if s in greens and i + 2 < len(rr) and rr[i + 1][0] not in greens \
                and rr[i + 2][0] in greens and rr[i + 2][0] != s and n < min_green:
            vb.append((starts[i], s, n))
    return {
        "a_green_to_red_no_yellow": va,
        "b_green_lt_min_cut": vb,
        "c_red_to_yellow": vc,
        "d_undefined_state": vd,
        "counts": {"a": len(va), "b": len(vb), "c": len(vc), "d": len(vd)},
        "total": len(va) + len(vb) + len(vc) + len(vd),
    }

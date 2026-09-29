"""
tram_mask.py — V2 tram-service action mask (pre-registration; used by V2 training).

Rule (V2): if a tram has been waiting at the stop line for >= T_max seconds, then
after min_green is satisfied ONLY the "Tram + right turns" phase (index 1) is a
valid action. This guarantees a bounded worst-case tram wait, layered on top of the
existing min_green / max_green mask.

T_max is a DESIGN parameter (candidate values 30 / 60 / 90 s). The mask never
overrides min_green: while the current phase is still within its min_green window
the base mask already forbids switching, and this function returns the base mask
unchanged in that case.

PHASE_TRAM = 1  (Tram + right turns), consistent with GREEN_PHASE_STATES[1].
"""
from __future__ import annotations

import numpy as np

PHASE_TRAM = 1


def tram_service_mask(base_mask, tram_max_wait_s: float, t_max: float,
                      min_green_satisfied: bool):
    """Return the V2-adjusted action mask.

    Args:
        base_mask: array-like of shape (n_phases,), 1.0 = valid, 0.0 = invalid
                   (already reflects min_green / max_green enforcement).
        tram_max_wait_s: the longest current wait among trams at the stop line (s).
        t_max: design threshold (s).
        min_green_satisfied: True if the current phase has met its min_green and a
                   switch is allowed this step.

    Returns:
        np.float32 array (n_phases,). If a tram has waited >= t_max and a switch is
        allowed, only PHASE_TRAM is valid (provided the base mask allows it);
        otherwise the base mask is returned unchanged.
    """
    base = np.asarray(base_mask, dtype=np.float32).copy()
    if tram_max_wait_s >= t_max and min_green_satisfied:
        forced = np.zeros_like(base)
        # Only force the tram phase if it is itself permissible under the base mask
        # (it always should be once min_green is satisfied). Fall back to base if not.
        if base[PHASE_TRAM] > 0.5:
            forced[PHASE_TRAM] = 1.0
            return forced
    return base

"""
test_v2_mask.py — unit test for the V2 tram-service mask (M4).

Golden behaviour: a tram waiting >= T_max forces ONLY the Tram+rights phase
(index 1) once min_green is satisfied; otherwise the base mask is unchanged.
Run: python test_v2_mask.py
"""
import numpy as np
from tram_mask import tram_service_mask, PHASE_TRAM

T_MAX = 60


def _check(name, got, exp):
    ok = np.array_equal(np.asarray(got, dtype=np.float32),
                        np.asarray(exp, dtype=np.float32))
    print(f"  {'PASS' if ok else 'FAIL'}  {name:<52} got={list(np.asarray(got))} exp={exp}")
    return ok


def main():
    print("=== V2 tram-service mask unit test (T_max=60 s) ===")
    results = []

    # 1. tram waited >= T_max, min_green satisfied -> ONLY phase 1 valid
    results.append(_check(
        "wait>=T_max & switch allowed -> force tram phase",
        tram_service_mask([1, 1, 1], tram_max_wait_s=90, t_max=T_MAX, min_green_satisfied=True),
        [0, 1, 0]))

    # 2. exactly at threshold -> force
    results.append(_check(
        "wait==T_max -> force tram phase",
        tram_service_mask([1, 1, 1], tram_max_wait_s=60, t_max=T_MAX, min_green_satisfied=True),
        [0, 1, 0]))

    # 3. tram wait below T_max -> base mask unchanged
    results.append(_check(
        "wait<T_max -> unchanged",
        tram_service_mask([1, 1, 1], tram_max_wait_s=30, t_max=T_MAX, min_green_satisfied=True),
        [1, 1, 1]))

    # 4. wait>=T_max but min_green NOT satisfied -> unchanged (cannot switch yet)
    results.append(_check(
        "wait>=T_max but min_green not satisfied -> unchanged",
        tram_service_mask([1, 0, 0], tram_max_wait_s=90, t_max=T_MAX, min_green_satisfied=False),
        [1, 0, 0]))

    # 5. wait>=T_max, switch allowed, but base already excludes tram phase (edge case)
    #    -> fall back to base (do not fabricate a valid tram action)
    results.append(_check(
        "wait>=T_max but base excludes tram phase -> fall back to base",
        tram_service_mask([1, 0, 1], tram_max_wait_s=90, t_max=T_MAX, min_green_satisfied=True),
        [1, 0, 1]))

    # 6. no tram waiting (wait=0) -> unchanged
    results.append(_check(
        "no tram waiting -> unchanged",
        tram_service_mask([1, 1, 1], tram_max_wait_s=0, t_max=T_MAX, min_green_satisfied=True),
        [1, 1, 1]))

    print(f"\n  {sum(results)}/{len(results)} checks passed")
    if not all(results):
        raise SystemExit(1)
    print("  ALL PASSED")


if __name__ == "__main__":
    main()

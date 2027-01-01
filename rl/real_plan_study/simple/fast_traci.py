"""fast_traci.py - run the unchanged real-plan episode core on libsumo (in-process SUMO).

Import this module BEFORE any rp_* module. It registers libsumo under the name `traci`, so
rp_episode / rp_scheduler / rp_detectors run unmodified. One simulation per process.
Results must equal the socket TraCI results; test_simple.py checks two committed validation
episodes.
"""
from __future__ import annotations

import os
import sys

import libsumo

_start = libsumo.start


def _start_compat(cmd, *args, **kwargs):
    return _start(cmd)


libsumo.start = _start_compat
libsumo.switch = lambda label: None
sys.modules["traci"] = libsumo
HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.dirname(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

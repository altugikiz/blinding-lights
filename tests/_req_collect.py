"""
_req_collect.py — pytest plugin used by test_traceability.py (not a test module).

Loaded with `python -m pytest --collect-only -p _req_collect` (tests/ on PYTHONPATH). After
collection it writes {nodeid: [requirement IDs from @pytest.mark.req]} as JSON to the file named
by the environment variable REQ_COLLECT_OUT.
"""
from __future__ import annotations

import json
import os


def pytest_collection_finish(session):
    out = {}
    for item in session.items:
        ids = []
        for mark in item.iter_markers(name="req"):
            ids.extend(mark.args)
        out[item.nodeid] = ids
    with open(os.environ["REQ_COLLECT_OUT"], "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1, sort_keys=True)

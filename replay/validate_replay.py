"""
validate_replay.py (branch replay-export) — standalone validator the Unity team can run on ANY
replay folder. No external dependencies (uses the bundled schema_check.py). Checks:
  - manifest.json / metrics.json against the JSON Schemas (replay/schema/)
  - CSV headers match the schema columns
  - manifest files[] sha256 match the files on disk
  - time continuity (signals every 1 s; vehicle time non-decreasing)
  - signal state-string length == number of TLS links (tls_links.json)
  - every vehicle's lane_id exists in network.json

Usage:
  python validate_replay.py <replay_folder> [<network_folder>]
Exit code 0 = VALID, 1 = INVALID.
"""
from __future__ import annotations
import sys
from pathlib import Path
import schema_check as SC

HERE = Path(__file__).resolve().parent


def main():
    if len(sys.argv) < 2:
        print("usage: python validate_replay.py <replay_folder> [<network_folder>]")
        sys.exit(2)
    replay = Path(sys.argv[1])
    netdir = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE/"network"
    print(f"Validating replay: {replay}")
    print(f"Against network:   {netdir}")
    problems = SC.validate_folder(replay, netdir)
    if not problems:
        print("RESULT: VALID — all checks passed.")
        sys.exit(0)
    print(f"RESULT: INVALID — {len(problems)} problem(s):")
    for p in problems:
        print("  -", p)
    sys.exit(1)


if __name__ == "__main__":
    main()

"""
sumo_bin.py — one rule for which SUMO binary the project's own launch code starts (SETUP.md §3:
"SUMO_HOME decides which SUMO runs, whatever is on PATH").

  * SUMO_HOME set   -> $SUMO_HOME/bin/<name> (<name>.exe on Windows), even if PATH has another SUMO.
                       The path is returned whether or not the file exists; callers that need to
                       skip when SUMO is missing check it with sumo_available().
  * SUMO_HOME unset -> <name> from PATH (shutil.which), or the bare name if PATH has none.

No imports beyond the standard library, so tests can load it before deciding whether to skip.
sumo-rl's own launch (sumolib.checkBinary) is not changed; it also looks in $SUMO_HOME/bin first
unless SUMO_BINARY is set.
"""
from __future__ import annotations

import os
import shutil


def sumo_binary(name: str = "sumo") -> str:
    """Path of the SUMO tool `name` (sumo, sumo-gui, netconvert, ...) per the rule above."""
    home = os.environ.get("SUMO_HOME")
    if home:
        exe = name + ".exe" if os.name == "nt" and not name.endswith(".exe") else name
        return os.path.join(home, "bin", exe)
    return shutil.which(name) or name


def sumo_available(name: str = "sumo") -> bool:
    """True when the binary sumo_binary(name) resolves to exists."""
    return os.path.isfile(sumo_binary(name))

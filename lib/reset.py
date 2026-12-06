"""freebase-reset: schedule a context reset for this terminal.

The model runs this from its Bash tool, then ends its reply. A helper terminal
waits for the turn to end, clears the conversation and sends the seed.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))

import state


def main() -> int:
    key = os.environ.get("HC_TERMINAL_ID")
    handoff = os.environ.get("FREEBASE_HANDOFF")
    if not key or not handoff:
        print("freebase-reset: not a Freebase session in a Herdr terminal; nothing was reset", file=sys.stderr)
        return 2
    path = Path(handoff)
    if not path.is_file() or not path.read_text(encoding="utf-8").strip():
        print(f"freebase-reset: {handoff} is empty; write the notes first; nothing was reset", file=sys.stderr)
        return 1
    r = subprocess.run(
        ["hc", "run", "--bg", "--no-parent", "--rm", "--name", f"fbreset-{key}", "--",
         sys.executable, "-I", str(LIB / "helper.py"), key, handoff],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        print(f"freebase-reset: hc run failed: {(r.stderr or r.stdout).strip()}", file=sys.stderr)
        return 1
    state.log("reset", f"{key} scheduled")
    print("reset scheduled: the conversation clears when this reply ends")
    return 0


if __name__ == "__main__":
    sys.exit(main())

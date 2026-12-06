"""freebase-reset: schedule a context action for this terminal.

Usage:
  freebase-reset                    start fresh from the notes in $FREEBASE_HANDOFF
  freebase-reset --compact TEXT     summarize the conversation; TEXT says what to keep

The model runs this from its Bash tool, then ends its reply. A helper terminal
waits for the turn to end and acts. freebase-context schedules edits the same way.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))

import state


def terminal() -> str | None:
    key = os.environ.get("HC_TERMINAL_ID")
    if not key or not os.environ.get("FREEBASE_HANDOFF"):
        print("freebase: not a Freebase session in a Herdr terminal; nothing was scheduled", file=sys.stderr)
        return None
    return key


def schedule(key: str, mode: str, arg: str) -> int:
    r = subprocess.run(
        ["hc", "run", "--bg", "--no-parent", "--rm", "--name", f"fbreset-{key}", "--",
         sys.executable, "-I", str(LIB / "helper.py"), key, mode, arg],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        print(f"freebase: hc run failed: {(r.stderr or r.stdout).strip()}", file=sys.stderr)
        return 1
    state.log("reset", f"{key} {mode} scheduled")
    print(f"{mode} scheduled: it runs when this reply ends")
    return 0


def main(argv: list[str]) -> int:
    key = terminal()
    if not key:
        return 2
    if argv[:1] == ["--compact"]:
        text = " ".join(argv[1:]).strip()
        if not text:
            print("freebase-reset: --compact needs the text that says what to keep", file=sys.stderr)
            return 1
        return schedule(key, "compact", text)
    handoff = os.environ["FREEBASE_HANDOFF"]
    path = Path(handoff)
    if not path.is_file() or not path.read_text(encoding="utf-8").strip():
        print(f"freebase-reset: {handoff} is empty; write the notes first; nothing was reset", file=sys.stderr)
        return 1
    return schedule(key, "reset", handoff)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

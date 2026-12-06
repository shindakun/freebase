"""Reset helper. Runs in its own Herdr terminal, started by freebase-reset.

Usage: helper.py <terminal> <handoff>

The seed follows /clear at once. /clear starts no turn, so a wait between the
two blocks until its timeout.

Each send runs without HC_TERMINAL_ID and HC_TERMINAL_SOCKET. With them,
herdr-core wraps the text in <hc from="..."> and /clear arrives as a chat
message.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import state

WAIT_S = 600
Hc = Callable[..., subprocess.CompletedProcess]


def hc(*args: str) -> subprocess.CompletedProcess:
    r = subprocess.run(["hc", *args], env=state.sender_free_env(), capture_output=True, text=True)
    state.log("reset", f"hc {' '.join(args)[:160]} -> {r.returncode} {(r.stdout or r.stderr).strip()[:200]}")
    return r


def status_of(r: subprocess.CompletedProcess) -> str | None:
    try:
        return json.loads(r.stdout).get("status")
    except (ValueError, AttributeError):
        return None


def seed(n: int, handoff: str) -> str:
    return f"Context reset {n}. Your notes are in {handoff}. Continue the task."


def run(term: str, handoff: str, call: Hc = hc) -> int:
    st = status_of(call("wait", term, "--timeout", str(WAIT_S)))
    if st not in ("idle", "done"):
        state.log("reset", f"{term} not reset: agent is {st}")
        return 1
    path = Path(handoff)
    if not path.is_file() or not path.read_text(encoding="utf-8").strip():
        call("send", term, f"Reset refused: {handoff} is empty.")
        return 1
    meter_file = state.meter_path(term)
    meter = state.load_json(meter_file, None) or state.new_meter(term)
    meter["resets"] += 1
    n = meter["resets"]
    archive = state.archive_dir() / f"{term}-{n}.md"
    archive.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, archive)
    state.save_json(meter_file, meter)
    if call("send", term, "/clear").returncode != 0:
        return 1
    return 0 if call("send", term, seed(n, handoff)).returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], sys.argv[2]))

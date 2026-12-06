"""Start Claude Code with the Freebase profile.

Usage: freebase [claude arguments...]

Arguments pass through to claude after the profile flags.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))  # python -I leaves the script folder off sys.path

import state

HOME = LIB.parent


def settings(python: str) -> dict:
    py = Path(python).as_posix()
    meter = (LIB / "meter.py").as_posix()
    status = (LIB / "status.py").as_posix()
    return {
        # Runs before the PostToolUse hook and saves the current call's usage for it.
        "statusLine": {"type": "command", "command": f'"{py}" -I "{status}"'},
        "permissions": {"allow": ["Bash"]},
        "autoCompactEnabled": False,
        "hooks": {
            "PostToolUse": [
                {"hooks": [{"type": "command", "command": f'"{py}" -I "{meter}"'}]}
            ]
        },
    }


def argv(claude: str, python: str, extra: list[str]) -> list[str]:
    # --tools takes a list of values: another flag must follow it, or a prompt becomes a tool name.
    return [
        claude,
        "--system-prompt-file", (HOME / "prompt" / "freebase.md").as_posix(),
        "--tools", "Bash",
        "--strict-mcp-config",
        "--settings", json.dumps(settings(python)),
        *extra,
    ]


def environment(key: str | None) -> dict[str, str]:
    env = dict(os.environ)
    env["FREEBASE_HOME"] = HOME.as_posix()
    env["FREEBASE_STATE"] = state.root().as_posix()
    env["PATH"] = str(HOME / "bin") + os.pathsep + env.get("PATH", "")
    if key:
        env["FREEBASE_HANDOFF"] = state.handoff_path(key).as_posix()
    else:
        # A freebase started from inside another one must not inherit its notes file.
        env.pop("FREEBASE_HANDOFF", None)
    return env


def prepare(key: str) -> None:
    """A new launch starts a new meter. Terminal IDs are reused after a terminal is removed."""
    state.save_json(state.meter_path(key), state.new_meter(key))
    state.live_path(key).unlink(missing_ok=True)
    handoff = state.handoff_path(key)
    handoff.parent.mkdir(parents=True, exist_ok=True)
    # Every handoff a reset used is already in the archive.
    handoff.unlink(missing_ok=True)


def main(extra: list[str]) -> int:
    claude = shutil.which("claude")
    if not claude:
        print("freebase: claude is not on PATH", file=sys.stderr)
        return 127
    key = os.environ.get("HC_TERMINAL_ID")
    if key:
        prepare(key)
    # Ctrl+C reaches every process on the console. Claude handles it; the launcher waits.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    return subprocess.call(argv(claude, sys.executable, extra), env=environment(key))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

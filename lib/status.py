"""Status line command.

Claude Code runs it after each change to the conversation, and before the
PostToolUse hook of a tool call. It saves the current call's usage as a live
snapshot for the meter hook, and prints a short meter for the person.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import state


def snapshot(event: dict[str, Any]) -> dict[str, Any]:
    cw = event.get("context_window") or {}
    model = event.get("model")
    return {
        "session": event.get("session_id"),
        "at": time.time(),
        "model": model.get("id") if isinstance(model, dict) else model,
        "window": cw.get("context_window_size"),
        "usage": cw.get("current_usage"),
        "cost": (event.get("cost") or {}).get("total_cost_usd"),
    }


def short(n: int | None) -> str:
    if not n:
        return "0"
    return f"{n / 1_000_000:.1f}M" if n >= 1_000_000 else f"{n / 1000:.0f}k" if n >= 1000 else str(n)


def text(snap: dict[str, Any], meter: dict[str, Any] | None) -> str:
    usage = snap.get("usage") or {}
    context = sum(int(usage.get(k) or 0) for k in
                  ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    over = " over budget" if context > state.budget() else ""
    parts = [f"freebase | context {short(context)}/{short(snap.get('window'))}{over}"]
    if meter:
        last = meter.get("last") or {}
        parts.append(f"turn {last.get('turn', 0)}")
        if last.get("cost") is not None:
            parts.append(state.money(last["cost"]))
        parts.append(f"resets {meter.get('resets', 0)}, compacts {meter.get('compacts', 0)}, "
                     f"edits {meter.get('edits', 0)}")
        parts.append(f"{(time.time() - meter['t0']) / 60:.0f} min")
    return " | ".join(parts)


def main() -> int:
    try:
        event = json.load(sys.stdin)
        snap = snapshot(event)
        key = os.environ.get("HC_TERMINAL_ID") or f"s-{snap['session']}"
        state.save_json(state.live_path(key), snap)
        print(text(snap, state.load_json(state.meter_path(key), None)))
    except Exception as exc:
        state.log("status", f"error: {exc!r}")
        print("freebase")
    return 0


if __name__ == "__main__":
    sys.exit(main())

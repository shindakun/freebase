"""PostToolUse hook: the meter.

Totals come from the session transcript. Claude Code writes the transcript in
batches, after this hook returns, so the transcript ends one API call early.
The status line command (status.py) runs before this hook and saves the
current call's usage as a live snapshot. The hook adds that snapshot unless
the transcript already holds the call.

A failure prints nothing and exits 0: the meter never blocks a tool call.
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

RECENT = 16  # entries of one API call are adjacent; a short window of IDs is enough
LIVE_MAX_AGE_S = 120.0


def new_session() -> dict[str, Any]:
    return {"offset": 0, "recent": [], "calls": 0, "in": 0, "cached": 0, "written": 0, "out": 0, "context": 0,
            "model": None}


def usage_parts(usage: dict[str, Any]) -> tuple[int, int, int, int]:
    """(context tokens, cache-read tokens, cache-write tokens, output tokens) of one API call."""
    fresh = int(usage.get("input_tokens") or 0)
    read = int(usage.get("cache_read_input_tokens") or 0)
    write = int(usage.get("cache_creation_input_tokens") or 0)
    return fresh + read + write, read, write, int(usage.get("output_tokens") or 0)


def scan(path: Path, sess: dict[str, Any], tool_use_id: str | None = None) -> bool:
    """Add usage from complete transcript lines after sess['offset']. Each message.id counts once.
    Returns whether a scanned line holds tool_use_id."""
    with path.open("rb") as f:
        f.seek(sess["offset"])
        data = f.read()
    end = data.rfind(b"\n") + 1  # a partial last line waits for the next call
    found = bool(tool_use_id) and tool_use_id.encode() in data[:end]
    for line in data[:end].splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("type") != "assistant":
            continue
        msg = entry.get("message") or {}
        mid, usage = msg.get("id"), msg.get("usage")
        if not mid or not isinstance(usage, dict) or mid in sess["recent"]:
            continue
        sess["recent"] = (sess["recent"] + [mid])[-RECENT:]
        context, read, write, out = usage_parts(usage)
        sess["calls"] += 1
        sess["in"] += context
        sess["cached"] += read
        sess["written"] = sess.get("written", 0) + write
        sess["out"] += out
        sess["context"] = context
        sess["model"] = msg.get("model") or sess["model"]
    sess["offset"] += end
    return found


def fresh_live(key: str, sid: str) -> dict[str, Any] | None:
    live = state.load_json(state.live_path(key), None)
    if not isinstance(live, dict) or live.get("session") != sid:
        return None
    if time.time() - float(live.get("at") or 0) > LIVE_MAX_AGE_S:
        return None
    return live


def totals(meter: dict[str, Any], current: str, live: dict[str, Any] | None, counted: bool) -> dict[str, Any]:
    sessions = meter["sessions"].values()
    cur = meter["sessions"][current]
    t = {
        "turn": sum(s["calls"] for s in sessions),
        "context": cur["context"],
        "window": None,
        "in": sum(s["in"] for s in sessions),
        "cached": sum(s["cached"] for s in sessions),
        "written": sum(s.get("written", 0) for s in sessions),
        "out": sum(s["out"] for s in sessions),
        "resets": meter.get("resets", 0),
        "compacts": meter.get("compacts", 0),
        "edits": meter.get("edits", 0),
        "cost": None,
        "minutes": (time.time() - meter["t0"]) / 60,
        "model": cur["model"],
    }
    if live and live.get("cost") is not None:
        cur["cost"] = float(live["cost"])
    costs = [s["cost"] for s in sessions if s.get("cost") is not None]
    if costs:
        t["cost"] = sum(costs)
    if live:
        t["window"] = live.get("window")
        t["model"] = live.get("model") or t["model"]
        usage = live.get("usage")
        if isinstance(usage, dict) and not counted:
            context, read, write, out = usage_parts(usage)
            t["turn"] += 1
            t["context"] = context
            t["in"] += context
            t["cached"] += read
            t["written"] += write
            t["out"] += out  # output so far; the transcript holds the final count on the next call
    # Without a fresh snapshot, keep the window of the last line shown.
    t["window"] = t["window"] or (meter.get("last") or {}).get("window") or state.context_window(t["model"])
    return t


def line(t: dict[str, Any]) -> str:
    window = f" / {t['window']:,}" if t["window"] else ""
    cost = f" | {state.money(t['cost'])} at API rates" if t.get("cost") is not None else ""
    limit = t.get("budget")
    over = "" if not limit else (f" (OVER BUDGET {limit:,})" if t["context"] > limit else f" (budget {limit:,})")
    return (f"[meter] turn {t['turn']} | context {t['context']:,}{window}{over} | in {t['in']:,} "
            f"(cached {t['cached']:,}, written {t.get('written', 0):,}) out {t['out']:,}{cost} | "
            f"resets {t['resets']}, compacts {t['compacts']}, edits {t['edits']} | {t['minutes']:.1f} min")


def run(event: dict[str, Any]) -> str:
    sid = event["session_id"]
    key = os.environ.get("HC_TERMINAL_ID") or f"s-{sid}"
    path = state.meter_path(key)
    meter = state.load_json(path, None) or state.new_meter(key)
    sess = meter["sessions"].setdefault(sid, new_session())
    counted = scan(Path(event["transcript_path"]), sess, event.get("tool_use_id"))
    t = totals(meter, sid, fresh_live(key, sid), counted)
    t["budget"] = state.budget()
    meter["last"] = {**t, "at": time.time(), "session": sid, "transcript": event["transcript_path"]}
    state.save_json(path, meter)
    return line(t)


def main() -> int:
    try:
        text = run(json.load(sys.stdin))
    except Exception as exc:
        state.log("meter", f"error: {exc!r}")
        return 0
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

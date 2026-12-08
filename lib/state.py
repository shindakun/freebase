"""Shared paths and state files for Freebase.

State lives in FREEBASE_STATE (default ~/.freebase):

    config.json             context budget and context window fallback per model
    meter/<key>.json        meter totals for one terminal
    live/<key>.json         the current API call, from the status line
    handoff/<key>.md        notes the model keeps across a reset
    handoff/archive/        every handoff used by a reset
    edit/<key>.json         a pending transcript edit from freebase-context
    edit/<key>.backup.jsonl the transcript the last edit replaced
    relaunch/<key>.json     the session the launcher resumes after /exit
    logs/                   hook and helper logs

<key> is the Herdr terminal ID (HC_TERMINAL_ID). Outside Herdr it is
"s-<session id>".
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

# herdr-core sets these in every terminal. A send with them set arrives wrapped in <hc from="...">.
HC_SENDER_VARS = ("HC_TERMINAL_ID", "HC_TERMINAL_SOCKET")


def root() -> Path:
    return Path(os.environ.get("FREEBASE_STATE") or Path.home() / ".freebase")


def meter_path(key: str) -> Path:
    return root() / "meter" / f"{key}.json"


def live_path(key: str) -> Path:
    return root() / "live" / f"{key}.json"


def handoff_path(key: str) -> Path:
    return root() / "handoff" / f"{key}.md"


def edit_path(key: str) -> Path:
    return root() / "edit" / f"{key}.json"


def relaunch_path(key: str) -> Path:
    return root() / "relaunch" / f"{key}.json"


def archive_dir() -> Path:
    return root() / "handoff" / "archive"


def log(name: str, text: str) -> None:
    path = root() / "logs" / f"{name}.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(path: Path, data: Any) -> None:
    """Write atomically: the hook and the reset helper both write meter files."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def new_meter(key: str) -> dict[str, Any]:
    return {"key": key, "t0": time.time(), "resets": 0, "compacts": 0, "edits": 0, "sessions": {}}


def context_window(model: str | None) -> int | None:
    """Fallback only: the status line reports the window of the running model."""
    if not model:
        return None
    cfg = load_json(root() / "config.json", {})
    return (cfg.get("context_windows") or {}).get(model)


DEFAULT_BUDGET = 80_000


def budget() -> int:
    """Context size at which the meter tells the model to act on its context."""
    raw = os.environ.get("FREEBASE_BUDGET") or load_json(root() / "config.json", {}).get("budget")
    try:
        return int(raw) if raw else DEFAULT_BUDGET
    except (TypeError, ValueError):
        return DEFAULT_BUDGET


def sender_free_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in HC_SENDER_VARS}


def money(usd: float) -> str:
    """Dollars, with a third decimal below $1 so small sessions do not read as zero."""
    return f"${usd:.2f}" if usd >= 1 else f"${usd:.3f}"

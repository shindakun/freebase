"""freebase-context: list or edit the items in this session's context.

Usage:
  freebase-context show                       numbered items with their size
  freebase-context drop 3-9 12 [--note TEXT]  remove items; TEXT takes their place

An item is one user message, or one assistant call with its tool results. A
drop runs when the reply ends: the session restarts in the same pane from
the edited transcript.
"""
from __future__ import annotations

import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))

import reset
import state
import transcript


def current(key: str) -> Path | None:
    last = (state.load_json(state.meter_path(key), {}) or {}).get("last") or {}
    path = last.get("transcript")
    return Path(path) if path and Path(path).is_file() else None


def show(path: Path) -> int:
    its = transcript.items(transcript.rows(path))
    total = sum(it["chars"] for it in its)
    print(f"{len(its)} items, about {total // 4:,} tokens. The current reply is not on disk yet.")
    for it in its:
        preview = " ".join(it["preview"].split())[:80]
        print(f"{it['n']:>4}  {it['kind']:<9} {it['chars'] // 4:>7,} tok  {preview}")
    return 0


def drop(key: str, path: Path, args: list[str]) -> int:
    note = None
    if "--note" in args:
        i = args.index("--note")
        note = " ".join(args[i + 1:]).strip() or None
        args = args[:i]
    limit = len(transcript.items(transcript.rows(path)))
    try:
        picked = transcript.parse_ranges(args, limit)
    except ValueError as e:
        print(f"freebase-context: {e}", file=sys.stderr)
        return 1
    if not picked:
        print("freebase-context: name the items to drop, such as 3-9 12", file=sys.stderr)
        return 1
    state.save_json(state.edit_path(key), {"transcript": str(path), "drop": sorted(picked), "note": note})
    return reset.schedule(key, "edit", str(state.edit_path(key)))


def main(argv: list[str]) -> int:
    key = reset.terminal()
    if not key:
        return 2
    path = current(key)
    if not path:
        print("freebase-context: no transcript yet; run a tool call first", file=sys.stderr)
        return 1
    if argv[:1] == ["show"]:
        return show(path)
    if argv[:1] == ["drop"]:
        return drop(key, path, argv[1:])
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

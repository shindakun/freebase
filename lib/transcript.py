"""Read and edit Claude Code session transcripts (JSONL).

Entries form a chain: each entry's parentUuid names the entry before it. An
item is one user message, or one assistant API call with the tool results
that answer it. An edit removes whole items, so a tool call never loses its
result. Attachments (instructions, environment) stay. The edited transcript
is written as a new session; `claude --resume <id>` opens it.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any


def rows(path: Path) -> list[dict[str, Any]]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _content(e: dict[str, Any]) -> Any:
    return (e.get("message") or {}).get("content")


def _tool_result_ids(e: dict[str, Any]) -> list[str]:
    c = _content(e)
    if not isinstance(c, list):
        return []
    return [b.get("tool_use_id") for b in c if isinstance(b, dict) and b.get("type") == "tool_result"]


def items(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Conversation items in order: {"uuids": [...], "kind": str, "chars": int, "preview": str}."""
    out: list[dict[str, Any]] = []
    by_call: dict[str, dict[str, Any]] = {}
    by_tool: dict[str, dict[str, Any]] = {}
    for e in entries:
        if e.get("isSidechain") or not e.get("uuid") or e.get("type") not in ("user", "assistant"):
            continue
        size = len(json.dumps(_content(e)))
        if e["type"] == "assistant":
            mid = (e.get("message") or {}).get("id") or e["uuid"]
            item = by_call.get(mid)
            if item is None:
                item = {"uuids": [], "kind": "assistant", "chars": 0, "preview": ""}
                by_call[mid] = item
                out.append(item)
            for b in _content(e) or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    by_tool[b.get("id")] = item
                    item["kind"] = "tool call"
                    item["preview"] = item["preview"] or json.dumps(b.get("input"))[:100]
                elif b.get("type") == "text" and not item["preview"]:
                    item["preview"] = b.get("text", "")[:100]
        else:
            ids = _tool_result_ids(e)
            if ids and ids[0] in by_tool:
                item = by_tool[ids[0]]
            else:
                if e.get("isMeta"):
                    continue
                c = _content(e)
                text = c if isinstance(c, str) else " ".join(
                    b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")
                item = {"uuids": [], "kind": "user", "chars": 0, "preview": text[:100]}
                out.append(item)
        item["uuids"].append(e["uuid"])
        item["chars"] += size
    for n, item in enumerate(out, 1):
        item["n"] = n
    return out


def parse_ranges(specs: list[str], limit: int) -> set[int]:
    """'3-9', '12' -> item numbers. Raises ValueError outside 1..limit."""
    picked: set[int] = set()
    for spec in specs:
        lo, _, hi = spec.partition("-")
        a, b = int(lo), int(hi or lo)
        if a < 1 or b > limit or a > b:
            raise ValueError(f"{spec}: items run from 1 to {limit}")
        picked.update(range(a, b + 1))
    return picked


def edit(src: Path, drop: set[int], note: str | None) -> tuple[Path, str]:
    """Write a copy of src without the dropped items, with note in place of the first one.
    Returns (new path, new session id)."""
    entries = rows(src)
    its = items(entries)
    dropped = {u for it in its if it["n"] in drop for u in it["uuids"]}
    if not dropped:
        raise ValueError("no items to drop")
    parent = {e["uuid"]: e.get("parentUuid") for e in entries if e.get("uuid")}
    first = next(e for e in entries if e.get("uuid") in dropped)
    new = str(uuid.uuid4())
    note_id = str(uuid.uuid4()) if note else None

    def kept(u: str | None) -> str | None:
        while u in dropped:
            if u == first["uuid"] and note_id:
                return note_id
            u = parent.get(u)
        return u

    out = []
    for e in entries:
        if note_id and e.get("uuid") == first["uuid"]:
            n = {k: first[k] for k in ("cwd", "version", "gitBranch", "userType", "entrypoint") if k in first}
            n.update(type="user", uuid=note_id, parentUuid=kept(first.get("parentUuid")), isSidechain=False,
                     sessionId=new, timestamp=first.get("timestamp"),
                     message={"role": "user", "content": f"[context note] {note}"})
            out.append(n)
        if e.get("uuid") in dropped:
            continue
        if e.get("parentUuid"):
            e["parentUuid"] = kept(e["parentUuid"])
        if "sessionId" in e:
            e["sessionId"] = new
        out.append(e)
    path = src.with_name(f"{new}.jsonl")
    path.write_text("".join(json.dumps(e) + "\n" for e in out), encoding="utf-8", newline="\n")
    return path, new

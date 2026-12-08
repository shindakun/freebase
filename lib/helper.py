"""Context action helper. Runs in its own Herdr terminal, started by freebase-reset or freebase-context.

Usage: helper.py <terminal> <mode> <arg>

  reset    arg = handoff file. Sends /clear, then a seed that points to the notes.
  compact  arg = what to keep. Sends /compact with that text, then a seed.
  edit     arg = edit request file. Writes the edited transcript as a new session, records it for the
           launcher, and sends /exit. The launcher resumes the new session; then the helper sends a seed.

A seed follows /clear at once: /clear starts no turn, so a wait between the two blocks until its timeout.
Each send runs without HC_TERMINAL_ID and HC_TERMINAL_SOCKET. With them, herdr-core wraps the text in
<hc from="..."> and a slash command arrives as a chat message.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import state
import transcript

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


def status_now(term: str, call: Hc) -> tuple[str | None, int]:
    try:
        d = json.loads(call("get", term, "--json").stdout)
    except (ValueError, AttributeError):
        return None, 0
    st = d.get("status") if isinstance(d.get("status"), dict) else {}
    return st.get("state"), int(d.get("status_ms") or 0)


def wait_idle(term: str, call: Hc, after_ms: int, limit_s: float, sleep=time.sleep) -> bool:
    """Wait for an idle or done status reported after after_ms."""
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        st, ms = status_now(term, call)
        if st in ("idle", "done") and ms > after_ms:
            return True
        sleep(1)
    return False


def seed(n: int, handoff: str) -> str:
    return f"Context reset {n}. Your notes are in {handoff}. Continue the task."


def count(term: str, field: str) -> tuple[dict, int]:
    meter = state.load_json(state.meter_path(term), None) or state.new_meter(term)
    meter[field] = meter.get(field, 0) + 1
    return meter, meter[field]


def do_reset(term: str, handoff: str, call: Hc) -> int:
    path = Path(handoff)
    if not path.is_file() or not path.read_text(encoding="utf-8").strip():
        call("send", term, f"Reset refused: {handoff} is empty.")
        return 1
    meter, n = count(term, "resets")
    archive = state.archive_dir() / f"{term}-{n}.md"
    archive.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, archive)
    state.save_json(state.meter_path(term), meter)
    if call("send", term, "/clear").returncode != 0:
        return 1
    return 0 if call("send", term, seed(n, handoff)).returncode == 0 else 1


# Claude Code reads a long pasted line as a message, not as a slash command. The command stays short and
# fixed; the model's text follows as an ordinary message after the summary.
COMPACT = "/compact Keep the task, its current state, decisions, open items and the user's instructions."


BOUNDARY_S = 30


CONTINUE = "Continue the task."


def with_notes(head: str, keep: str) -> str:
    """head, the model's notes, then CONTINUE. Notes that end with CONTINUE do not get it twice."""
    keep = keep.strip()
    tail = "" if keep.endswith(CONTINUE) else f" {CONTINUE}"
    return f"{head} {keep}{tail}"


def compacted_since(path: Path | None, offset: int) -> bool:
    """True when the transcript gained a compact_boundary entry after offset."""
    if not path:
        return False
    try:
        with open(path, "rb") as f:
            f.seek(offset)
            return b'"compact_boundary"' in f.read()
    except OSError:
        return False


def do_compact(term: str, keep: str, call: Hc, sleep=time.sleep) -> int:
    last = state.load_json(state.meter_path(term), {}).get("last") or {}
    path = Path(last["transcript"]) if last.get("transcript") else None
    offset = path.stat().st_size if path and path.exists() else 0
    sent_ms = int(time.time() * 1000)
    if call("send", term, COMPACT).returncode != 0:
        return 1
    if not wait_idle(term, call, sent_ms, WAIT_S, sleep):
        state.log("reset", f"{term} compact: no idle status after {WAIT_S}s; no seed sent")
        return 1
    # The idle status can arrive before the boundary entry reaches the file.
    for _ in range(BOUNDARY_S):
        if compacted_since(path, offset):
            break
        sleep(1)
    else:
        state.log("reset", f"{term} compact: no compact_boundary in {path}")
        call("send", term, with_notes("Compaction failed. Your notes:", keep))
        return 1
    meter, n = count(term, "compacts")
    state.save_json(state.meter_path(term), meter)
    text = with_notes(f"Context compacted ({n}). Your notes from before the compaction:", keep)
    return 0 if call("send", term, text).returncode == 0 else 1


def keep_one_backup(term: str, old: Path) -> None:
    """Move the replaced transcript out of the project folder. Each edit replaces the last backup."""
    backup = state.root() / "edit" / f"{term}.backup.jsonl"
    try:
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.unlink(missing_ok=True)
        shutil.move(str(old), str(backup))
    except OSError as e:
        state.log("reset", f"{term} edit: could not move {old}: {e}")


def do_edit(term: str, request: str, call: Hc, sleep=time.sleep) -> int:
    req = state.load_json(Path(request), None)
    if not req:
        state.log("reset", f"{term} edit: no request at {request}")
        return 1
    try:
        path, new = transcript.edit(Path(req["transcript"]), set(req["drop"]), req.get("note"))
    except (OSError, ValueError, KeyError, StopIteration) as e:
        call("send", term, f"Edit refused: {e}")
        return 1
    meter, n = count(term, "edits")
    # The new file repeats the usage of the kept calls; the meter counts only what comes after.
    sess = meter["sessions"].setdefault(new, {"offset": 0, "recent": [], "calls": 0, "in": 0, "cached": 0,
                                              "written": 0, "out": 0, "context": 0, "model": None})
    sess["offset"] = path.stat().st_size
    state.save_json(state.meter_path(term), meter)
    state.save_json(state.relaunch_path(term), {"resume": new})
    Path(request).unlink(missing_ok=True)
    sent_ms = int(time.time() * 1000)
    if call("send", term, "/exit").returncode != 0:
        return 1
    if not wait_idle(term, call, sent_ms, 120, sleep):
        state.log("reset", f"{term} edit {n}: the resumed session did not report idle; no seed sent")
        return 1
    keep_one_backup(term, Path(req["transcript"]))
    dropped = ", ".join(str(i) for i in req["drop"])
    text = f"Context edited ({n}): removed items {dropped}. Continue the task."
    return 0 if call("send", term, text).returncode == 0 else 1


def run(term: str, mode: str, arg: str, call: Hc = hc, sleep=time.sleep) -> int:
    st = status_of(call("wait", term, "--timeout", str(WAIT_S)))
    if st not in ("idle", "done"):
        state.log("reset", f"{term} {mode} not run: agent is {st}")
        return 1
    if mode == "reset":
        return do_reset(term, arg, call)
    if mode == "compact":
        return do_compact(term, arg, call, sleep)
    if mode == "edit":
        return do_edit(term, arg, call, sleep)
    state.log("reset", f"{term}: unknown mode {mode}")
    return 2


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], sys.argv[2], sys.argv[3]))

"""Side-by-side benchmark: a default Claude pane and a Freebase pane on the same task.

Usage: python -I bench/run.py TASK [--model opus] [--timeout-min 45] [--profiles default,freebase]

Each profile gets its own copy of the task's starting folder under
~/.freebase-bench/<run>/<task>/<profile>, an interactive Claude Code session in a
herdr-core terminal, and the task text as its first message. When both finish,
the task's check.py scores each folder, and the transcripts give the usage.
Records go to docs/runs/<run>-<task>.json. docs/runs/README.md is rebuilt from
all records.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

BENCH = Path(__file__).resolve().parent
REPO = BENCH.parent
sys.path.insert(0, str(REPO / "lib"))

import state  # noqa: E402

RUNS = REPO / "docs" / "runs"
SETTLE_S = 20
PEEK = re.compile(r"bench[\\/]+tasks")  # the task source, with any path separators


def hc(*args: str, timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["hc", *args], env=state.sender_free_env(), capture_output=True, text=True,
                          timeout=timeout)


def hc_json(*args: str) -> dict:
    r = hc(*args)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}


def argv(profile: str, model: str) -> list[str]:
    if profile == "freebase":
        launcher = REPO / "bin" / ("freebase.cmd" if os.name == "nt" else "freebase")
        return [str(launcher), "--model", model]
    return ["claude", "--model", model]


def prepare(task: str, folder: Path) -> None:
    seed = BENCH / "tasks" / task / "seed"
    folder.mkdir(parents=True)
    if seed.is_dir():
        shutil.copytree(seed, folder, dirs_exist_ok=True)
    setup = BENCH / "tasks" / task / "setup.py"
    if setup.is_file():
        subprocess.run([sys.executable, "-I", str(setup), str(folder)], check=True)


def status(term: str) -> dict:
    st = hc_json("get", term, "--json").get("status")
    return st if isinstance(st, dict) else {}


def ready(term: str, limit_s: float = 90) -> bool:
    """Answer the folder trust dialog, then wait for the first idle prompt."""
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        st = status(term)
        if st.get("state") == "blocked" and "trust" in (st.get("msg") or ""):
            hc("keys", term, "down", "enter")
        elif st.get("state") == "idle":
            return True
        time.sleep(1)
    return False


def reset_pending(term: str) -> bool:
    for t in hc_json("ls", "--json").get("terminals", []):
        if t.get("name") == f"fbreset-{term}" and t.get("state") == "live":
            return True
    return False


def finish(term: str, limit_s: float, rec: dict, approve: bool) -> str:
    """Wait until the agent is done and stays done. A Freebase reset makes it work again.
    With approve, a permission prompt gets Enter (its first choice, allow) and is counted."""
    end = time.monotonic() + limit_s
    rec["approvals"] = 0
    while time.monotonic() < end:
        hc("wait", term, "--timeout", "120", timeout=180)
        st = status(term)
        if st.get("state") == "blocked":
            if approve and st.get("kind") == "permission":
                rec["approvals"] += 1
                hc("keys", term, "enter")
                time.sleep(3)
                continue
            return "blocked"
        st = st.get("state")
        if st in ("done", "idle"):
            settled = time.monotonic() + SETTLE_S
            while time.monotonic() < settled:
                time.sleep(2)
                if status(term).get("state") == "working" or reset_pending(term):
                    break
            else:
                return "done"
    return "timeout"


def project_dir(folder: Path) -> Path:
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(folder))


def stamp(ts: str | None) -> float | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def usage(folder: Path) -> dict:
    calls, tools, sessions = {}, set(), set()
    sub_calls, compactions, peeked = 0, [], False
    first_user, last_assistant = None, None
    for path in sorted(project_dir(folder).rglob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if PEEK.search(line):
                peeked = True
            if e.get("subtype") == "compact_boundary":
                meta = e.get("compactMetadata") or {}
                compactions.append({"trigger": meta.get("trigger"), "pre_tokens": meta.get("preTokens"),
                                    "post_tokens": meta.get("postTokens")})
            t = stamp(e.get("timestamp"))
            if e.get("type") == "user" and t and not e.get("isMeta"):
                first_user = t if first_user is None else min(first_user, t)
            if e.get("type") != "assistant":
                continue
            msg = e.get("message") or {}
            for block in msg.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tools.add(block.get("id"))
            mid, u = msg.get("id"), msg.get("usage")
            if t:
                last_assistant = t if last_assistant is None else max(last_assistant, t)
            if not mid or not isinstance(u, dict) or mid in calls:
                continue
            context = sum(int(u.get(k) or 0) for k in
                          ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            calls[mid] = (context, int(u.get("cache_read_input_tokens") or 0), int(u.get("output_tokens") or 0))
            if e.get("isSidechain"):
                sub_calls += 1
            else:
                sessions.add(e.get("sessionId"))
    vals = list(calls.values())
    return {
        "api_calls": len(vals),
        "subagent_calls": sub_calls,
        "tool_calls": len(tools),
        "sessions": len(sessions),
        "tokens_in": sum(v[0] for v in vals),
        "tokens_cached": sum(v[1] for v in vals),
        "tokens_out": sum(v[2] for v in vals),
        "peak_context": max((v[0] for v in vals), default=0),
        "compactions": compactions,
        "peeked": peeked,
        "minutes": round((last_assistant - first_user) / 60, 2) if first_user and last_assistant else None,
    }


def score(task: str, folder: Path) -> dict:
    r = subprocess.run([sys.executable, "-I", str(BENCH / "tasks" / task / "check.py"), str(folder)],
                       capture_output=True, text=True, timeout=600)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"pass": False, "score": 0, "max": None, "detail": (r.stderr or r.stdout)[-300:]}


def run_profile(task: str, profile: str, model: str, folder: Path, text: str, limit_s: float, out: dict,
                approve: bool) -> None:
    name = f"b-{task[:8]}-{profile[:8]}-{folder.parents[1].name[-4:]}"
    started = hc_json("run", "--bg", "--json", "--no-parent", "--name", name, "--cwd", str(folder), "--",
                      *argv(profile, model))
    term = started.get("address")
    rec = {"profile": profile, "terminal": term, "folder": str(folder)}
    out[profile] = rec
    if not term:
        rec["outcome"] = "start failed"
        return
    try:
        if not ready(term):
            rec["outcome"] = "not ready"
            return
        hc("send", term, text)
        rec["outcome"] = finish(term, limit_s, rec, approve)
        meter = state.load_json(state.meter_path(term), {}) if profile == "freebase" else {}
        rec["resets"] = meter.get("resets", 0)
    finally:
        hc("kill", term)
        time.sleep(1)
        hc("rm", term)


def table() -> None:
    rows = []
    for p in sorted(RUNS.glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        for prof in ("default", "freebase"):
            x = r["results"].get(prof)
            if not x:
                continue
            u, s = x.get("usage", {}), x.get("check", {})
            extra = [f"{len(u.get('compactions') or [])} compactions"] if u.get("compactions") else []
            extra += [f"{x['approvals']} approvals"] if x.get("approvals") else []
            extra += ["read the task source"] if u.get("peeked") else []
            outcome = x.get("outcome") + (f" ({', '.join(extra)})" if extra else "")
            rows.append(f"| {r['run']} | {r['task']} | {r['model']} | {prof} | {outcome} | "
                        f"{s.get('score')}/{s.get('max')} | {u.get('api_calls')} | {u.get('tool_calls')} | "
                        f"{u.get('tokens_in', 0):,} | {u.get('tokens_cached', 0):,} | {u.get('tokens_out', 0):,} | "
                        f"{u.get('peak_context', 0):,} | {x.get('resets', 0)} | {u.get('minutes')} |")
    head = ("# Benchmark runs\n\nOne row per profile per run. Rebuilt by `bench/run.py` from the JSON records in "
            "this folder.\n\n| Run | Task | Model | Profile | Outcome | Score | API calls | Tool calls | "
            "Tokens in | Cached | Tokens out | Peak context | Resets | Minutes |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n")
    (RUNS / "README.md").write_text(head + "\n".join(rows) + "\n", encoding="utf-8", newline="\n")


def main(args: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("task", choices=sorted(d.name for d in (BENCH / "tasks").iterdir() if d.is_dir()))
    p.add_argument("--model", default="opus")
    p.add_argument("--timeout-min", type=float, default=45)
    p.add_argument("--profiles", default="default,freebase")
    p.add_argument("--approve", action="store_true", help="answer permission prompts with Enter and count them")
    a = p.parse_args(args)
    run_id = time.strftime("%Y%m%d-%H%M%S")
    base = Path.home() / ".freebase-bench" / run_id / a.task
    text = (BENCH / "tasks" / a.task / "task.md").read_text(encoding="utf-8").strip()
    results: dict = {}
    threads = []
    for profile in a.profiles.split(","):
        folder = base / profile
        prepare(a.task, folder)
        th = threading.Thread(target=run_profile,
                              args=(a.task, profile, a.model, folder, text, a.timeout_min * 60, results, a.approve))
        th.start()
        threads.append(th)
    for th in threads:
        th.join()
    for profile, rec in results.items():
        folder = Path(rec["folder"])
        rec["check"] = score(a.task, folder)
        rec["usage"] = usage(folder)
        # Records are committed: keep the home folder out of them.
        rec["folder"] = "~/" + folder.relative_to(Path.home()).as_posix()
    RUNS.mkdir(parents=True, exist_ok=True)
    record = {"run": run_id, "task": a.task, "model": a.model, "results": results}
    (RUNS / f"{run_id}-{a.task}.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8",
                                                  newline="\n")
    table()
    print(json.dumps(record, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Offline tests. Run: python -I tests/test_freebase.py"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "lib"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(LIB.parent))
sys.path.insert(0, str(LIB.parent / "bench"))

import helper
import install
import launch
import meter
import run as bench
import status
import transcript
import state


def assistant(mid: str, fresh: int, read: int, write: int, out: int, model: str = "claude-opus-5-5") -> str:
    usage = {"input_tokens": fresh, "cache_read_input_tokens": read,
             "cache_creation_input_tokens": write, "output_tokens": out}
    return json.dumps({"type": "assistant", "message": {"id": mid, "model": model, "usage": usage}}) + "\n"


class StateDir(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("FREEBASE_STATE")
        os.environ["FREEBASE_STATE"] = self.tmp.name
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        if self.old is None:
            os.environ.pop("FREEBASE_STATE", None)
        else:
            os.environ["FREEBASE_STATE"] = self.old
        self.tmp.cleanup()


class MeterTest(StateDir):
    def test_counts_each_message_id_once(self) -> None:
        t = self.dir / "t.jsonl"
        t.write_bytes((assistant("a", 2, 0, 3837, 102) * 2 + assistant("b", 2, 3837, 146, 201) * 2).encode())
        s = meter.new_session()
        meter.scan(t, s)
        self.assertEqual(s["calls"], 2)
        self.assertEqual(s["context"], 2 + 3837 + 146)
        self.assertEqual(s["in"], 3839 + 3985)
        self.assertEqual(s["cached"], 3837)
        self.assertEqual(s["written"], 3837 + 146)
        self.assertEqual(s["out"], 303)

    def test_partial_line_waits_and_offset_resumes(self) -> None:
        t = self.dir / "t.jsonl"
        full = assistant("a", 1, 0, 10, 5)
        t.write_bytes((full + assistant("b", 1, 10, 0, 5)[:20]).encode())
        s = meter.new_session()
        meter.scan(t, s)
        self.assertEqual((s["calls"], s["offset"]), (1, len(full.encode())))
        t.write_bytes((full + assistant("b", 1, 10, 0, 5) + assistant("a", 1, 0, 10, 5)).encode())
        meter.scan(t, s)
        self.assertEqual(s["calls"], 2)  # the repeated "a" is in the recent window

    def test_ignores_other_entries_and_bad_json(self) -> None:
        t = self.dir / "t.jsonl"
        t.write_bytes(('{"type":"user"}\nnot json\n' + assistant("a", 1, 2, 3, 4)).encode())
        s = meter.new_session()
        meter.scan(t, s)
        self.assertEqual(s["calls"], 1)

    def test_run_sums_sessions_and_writes_state(self) -> None:
        os.environ["HC_TERMINAL_ID"] = "t9"
        try:
            a, b = self.dir / "a.jsonl", self.dir / "b.jsonl"
            a.write_bytes((assistant("a1", 1, 0, 100, 10)).encode())
            b.write_bytes((assistant("b1", 1, 50, 0, 7)).encode())
            meter.run({"session_id": "A", "transcript_path": str(a)})
            text = meter.run({"session_id": "B", "transcript_path": str(b)})
        finally:
            del os.environ["HC_TERMINAL_ID"]
        self.assertIn("turn 2 |", text)
        self.assertIn("context 51 (budget 80,000) |", text)  # no live snapshot, no config: no window
        self.assertIn("in 152 (cached 50, written 100) out 17", text)
        saved = state.load_json(state.meter_path("t9"), {})
        self.assertEqual(saved["last"]["turn"], 2)

    def live(self, sid: str, fresh: int, read: int, write: int, out: int, age: float = 0.0) -> None:
        usage = {"input_tokens": fresh, "cache_read_input_tokens": read,
                 "cache_creation_input_tokens": write, "output_tokens": out}
        state.save_json(state.live_path("t9"), {"session": sid, "at": time.time() - age, "model": "m",
                                                "window": 1_000_000, "usage": usage})

    def run_t9(self, transcript: str, tool_use_id: str = "toolu_X") -> str:
        p = self.dir / "a.jsonl"
        p.write_bytes(transcript.encode())
        os.environ["HC_TERMINAL_ID"] = "t9"
        try:
            return meter.run({"session_id": "A", "transcript_path": str(p), "tool_use_id": tool_use_id})
        finally:
            del os.environ["HC_TERMINAL_ID"]

    def test_live_snapshot_adds_the_call_not_yet_on_disk(self) -> None:
        self.live("A", 2, 4000, 300, 16)
        text = self.run_t9(assistant("a1", 1, 0, 100, 10))
        self.assertIn("turn 2 |", text)
        self.assertIn("context 4,302 / 1,000,000", text)
        self.assertIn("in 4,403 (cached 4,000, written 400) out 26", text)

    def test_live_snapshot_skipped_when_call_is_on_disk(self) -> None:
        self.live("A", 2, 4000, 300, 16)
        entry = json.loads(assistant("a1", 2, 4000, 300, 72))
        entry["message"]["content"] = [{"type": "tool_use", "id": "toolu_X"}]
        text = self.run_t9(json.dumps(entry) + "\n")
        self.assertIn("turn 1 |", text)
        self.assertIn("out 72 |", text)
        self.assertIn("/ 1,000,000", text)

    def test_stale_or_foreign_snapshot_ignored(self) -> None:
        self.live("A", 2, 4000, 300, 16, age=meter.LIVE_MAX_AGE_S + 5)
        self.assertIn("turn 1 |", self.run_t9(assistant("a1", 1, 0, 100, 10)))
        self.live("OTHER", 2, 4000, 300, 16)
        self.assertIn("turn 2 |", self.run_t9(assistant("a1", 1, 0, 100, 10) + assistant("a2", 1, 0, 100, 10)))

    def test_main_never_fails(self) -> None:
        r = subprocess.run([sys.executable, "-I", str(LIB / "meter.py")], input="{}", capture_output=True,
                           text=True, env={**os.environ, "FREEBASE_STATE": self.tmp.name})
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertIn("error", (self.dir / "logs" / "meter.log").read_text(encoding="utf-8"))

    def test_config_window_fallback(self) -> None:
        self.assertIsNone(state.context_window("some-other-model"))
        (self.dir / "config.json").write_bytes(('{"context_windows": {"some-other-model": 200000}}').encode())
        self.assertEqual(state.context_window("some-other-model"), 200000)


class StatusTest(StateDir):
    EVENT = {"session_id": "S", "model": {"id": "claude-opus-5-5", "display_name": "Opus"},
             "context_window": {"context_window_size": 1_000_000,
                                "current_usage": {"input_tokens": 2, "cache_read_input_tokens": 60_000,
                                                  "cache_creation_input_tokens": 1_200, "output_tokens": 16}}}

    def test_snapshot_and_text(self) -> None:
        snap = status.snapshot(self.EVENT)
        self.assertEqual((snap["model"], snap["window"], snap["session"]), ("claude-opus-5-5", 1_000_000, "S"))
        self.assertEqual(status.text(snap, None), "freebase | context 61k/1.0M")
        m = {"t0": time.time(), "resets": 2, "edits": 1, "last": {"turn": 9, "cost": 0.0123}}
        self.assertEqual(status.text(snap, m),
                         "freebase | context 61k/1.0M | turn 9 | $0.012 | resets 2, compacts 0, edits 1 | 0 min")
        os.environ["FREEBASE_BUDGET"] = "60000"
        try:
            self.assertEqual(status.text(snap, None), "freebase | context 61k/1.0M over budget")
        finally:
            del os.environ["FREEBASE_BUDGET"]

    def test_main_writes_live_file(self) -> None:
        env = {**os.environ, "FREEBASE_STATE": self.tmp.name, "HC_TERMINAL_ID": "t5"}
        r = subprocess.run([sys.executable, "-I", str(LIB / "status.py")], input=json.dumps(self.EVENT),
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.stdout.strip(), "freebase | context 61k/1.0M")
        self.assertEqual(state.load_json(state.live_path("t5"), {})["session"], "S")


class FakeHc:
    def __init__(self, status: str = "done") -> None:
        self.status, self.calls = status, []

    def __call__(self, *args: str) -> subprocess.CompletedProcess:
        self.calls.append(args)
        if args[0] == "wait":
            out = json.dumps({"status": self.status})
        elif args[0] == "get":
            out = json.dumps({"status": {"state": "idle"}, "status_ms": int(time.time() * 1000) + 1000})
        else:
            out = "{}"
        return subprocess.CompletedProcess(args, 0, out, "")


class HelperTest(StateDir):
    def handoff(self, text: str) -> str:
        p = self.dir / "handoff" / "t3.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((text).encode())
        return str(p)

    def test_clear_then_seed_with_no_wait_between(self) -> None:
        h, fake = self.handoff("keep this"), FakeHc()
        self.assertEqual(helper.run("t3", "reset", h, fake), 0)
        self.assertEqual([c[0] for c in fake.calls], ["wait", "send", "send"])
        self.assertEqual(fake.calls[1], ("send", "t3", "/clear"))
        self.assertEqual(fake.calls[2], ("send", "t3", helper.seed(1, h)))
        self.assertEqual((state.archive_dir() / "t3-1.md").read_text(encoding="utf-8"), "keep this")
        self.assertEqual(state.load_json(state.meter_path("t3"), {})["resets"], 1)

    def test_reset_count_increments(self) -> None:
        h = self.handoff("x")
        helper.run("t3", "reset", h, FakeHc())
        fake = FakeHc()
        helper.run("t3", "reset", h, fake)
        self.assertIn("Context reset 2.", fake.calls[2][2])

    def test_still_working_sends_nothing(self) -> None:
        fake = FakeHc("working")
        self.assertEqual(helper.run("t3", "reset", self.handoff("x"), fake), 1)
        self.assertEqual([c[0] for c in fake.calls], ["wait"])

    def test_empty_handoff_refused(self) -> None:
        fake = FakeHc()
        self.assertEqual(helper.run("t3", "reset", self.handoff("  \n"), fake), 1)
        self.assertEqual(fake.calls[1][2][:14], "Reset refused:")
        self.assertFalse(state.archive_dir().exists())

    def test_sends_drop_sender_variables(self) -> None:
        os.environ["HC_TERMINAL_ID"], os.environ["HC_TERMINAL_SOCKET"] = "t8", "x"
        try:
            env = state.sender_free_env()
        finally:
            del os.environ["HC_TERMINAL_ID"], os.environ["HC_TERMINAL_SOCKET"]
        self.assertNotIn("HC_TERMINAL_ID", env)
        self.assertNotIn("HC_TERMINAL_SOCKET", env)


class LaunchTest(StateDir):
    def test_argv_profile(self) -> None:
        a = launch.argv("claude", sys.executable, ["-p", "hi"])
        self.assertEqual(a[a.index("--system-prompt-snapshot") + 1], "off")
        i = a.index("--tools")
        self.assertEqual(a[i + 1:i + 3], ["Bash", "--strict-mcp-config"])
        self.assertEqual(a[-2:], ["-p", "hi"])
        s = json.loads(a[a.index("--settings") + 1])
        self.assertEqual(s["permissions"]["allow"], ["Bash"])
        self.assertIs(s["autoCompactEnabled"], False)
        self.assertTrue(s["statusLine"]["command"].endswith('/lib/status.py"'))
        cmd = s["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
        self.assertTrue(cmd.startswith(f'"{Path(sys.executable).as_posix()}" -I "') and cmd.endswith('/lib/meter.py"'))

    def test_prepare_resets_meter_and_clears_handoff(self) -> None:
        state.save_json(state.meter_path("t4"), {"resets": 5})
        h = state.handoff_path("t4")
        h.parent.mkdir(parents=True, exist_ok=True)
        h.write_bytes(("stale").encode())
        launch.prepare("t4")
        self.assertEqual(state.load_json(state.meter_path("t4"), {})["resets"], 0)
        self.assertFalse(h.exists())

    def test_wrappers_point_at_existing_scripts(self) -> None:
        bin_dir = LIB.parent / "bin"
        for name, script in (("freebase", "launch.py"), ("freebase-reset", "reset.py"),
                             ("freebase-context", "context.py")):
            cmd = (bin_dir / f"{name}.cmd").read_bytes()
            self.assertIn(f"..\\lib\\{script}".encode(), cmd)
            self.assertNotIn(b"\r", cmd.replace(b"\r\n", b""))
            self.assertIn(f"/../lib/{script}".encode(), (bin_dir / name).read_bytes())
            self.assertTrue((LIB / script).is_file())

    @unittest.skipIf(os.name == "nt", "POSIX signal inheritance")
    def test_child_gets_default_sigint(self) -> None:
        import signal
        probe = [sys.executable, "-I", "-c", "import signal; print(signal.getsignal(signal.SIGINT) == signal.SIG_IGN)"]
        old = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            ignored = subprocess.run(probe, capture_output=True, text=True).stdout.strip()
            restored = subprocess.run(probe, capture_output=True, text=True, **launch.child_options()).stdout.strip()
        finally:
            signal.signal(signal.SIGINT, old)
        self.assertEqual((ignored, restored), ("True", "False"))

    def test_environment(self) -> None:
        env = launch.environment("t4")
        self.assertTrue(env["FREEBASE_HANDOFF"].endswith("handoff/t4.md"))
        self.assertTrue(env["PATH"].startswith(str(launch.HOME / "bin")))
        os.environ["FREEBASE_HANDOFF"] = "parent.md"
        try:
            inherited = "FREEBASE_HANDOFF" in launch.environment(None)
        finally:
            del os.environ["FREEBASE_HANDOFF"]
        self.assertFalse(inherited)  # assertNotIn would print the whole environment


class BenchTest(StateDir):
    def test_project_dir_mangles_like_claude_code(self) -> None:
        self.assertEqual(bench.project_dir(Path("Z:/tmp/fbproj")).name, "Z--tmp-fbproj")
        self.assertEqual(bench.project_dir(Path("/home/u/.x_y")).name, "-home-u--x-y")

    def test_usage_counts_calls_tools_sessions_and_time(self) -> None:
        folder = self.dir / "work"
        proj = self.dir / "proj"
        (proj / "s1" / "subagents").mkdir(parents=True)

        def entry(kind, mid=None, ts="2026-12-06T10:00:00Z", sid="s1", side=False, tool=None, u=(1, 0, 10, 5)):
            e = {"type": kind, "timestamp": ts, "sessionId": sid, "isSidechain": side}
            if kind == "assistant":
                content = [{"type": "tool_use", "id": tool}] if tool else []
                e["message"] = {"id": mid, "content": content, "usage": {
                    "input_tokens": u[0], "cache_read_input_tokens": u[1],
                    "cache_creation_input_tokens": u[2], "output_tokens": u[3]}}
            return json.dumps(e)

        (proj / "s1.jsonl").write_bytes("\n".join([
            entry("user"),
            entry("assistant", "m1", "2026-12-06T10:00:30Z", tool="t1", u=(1, 0, 100, 5)),
            entry("assistant", "m1", "2026-12-06T10:00:30Z", tool="t1", u=(1, 0, 100, 5)),
            entry("assistant", "m2", "2026-12-06T10:03:00Z", u=(1, 100, 50, 7)),
        ]).encode())
        (proj / "s1" / "subagents" / "a.jsonl").write_bytes(
            entry("assistant", "m3", "2026-12-06T10:01:00Z", side=True, tool="t2", u=(2, 0, 20, 3)).encode())
        old = bench.project_dir
        bench.project_dir = lambda _f: proj
        try:
            u = bench.usage(folder)
        finally:
            bench.project_dir = old
        self.assertEqual((u["api_calls"], u["subagent_calls"], u["tool_calls"], u["sessions"]), (3, 1, 2, 1))
        self.assertEqual((u["tokens_in"], u["tokens_cached"], u["tokens_out"]), (101 + 151 + 22, 100, 15))
        self.assertEqual((u["peak_context"], u["minutes"]), (151, 3.0))


class BenchTaskTest(StateDir):
    """The seed of each task fails its check. A correct answer passes."""

    def check(self, task: str):
        path = LIB.parent / "bench" / "tasks" / task / "check.py"
        spec = importlib.util.spec_from_file_location(f"check_{task}", path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_bugfix_seed_fails(self) -> None:
        r = self.check("bugfix").main(LIB.parent / "bench" / "tasks" / "bugfix" / "seed")
        self.assertFalse(r["pass"])
        self.assertLess(r["score"], r["max"])

    def test_feature_seed_fails_reference_passes(self) -> None:
        m, task = self.check("feature"), LIB.parent / "bench" / "tasks" / "feature"
        self.assertEqual(m.main(task / "seed")["score"], 0)
        shutil.copyfile(task / "reference.py", self.dir / "cfgparse.py")
        self.assertTrue(m.main(self.dir)["pass"])

    def test_longspec_reference_passes(self) -> None:
        task = LIB.parent / "bench" / "tasks" / "longspec"
        m = self.check("longspec")
        (self.dir / "pricing.py").write_text(
            f"import sys\nsys.path.insert(0, {str(task)!r})\nimport gen\nDATA = gen.build()\n"
            "def price(order):\n    return gen.price(DATA, order)\n", encoding="utf-8")
        self.assertTrue(m.main(self.dir)["pass"])
        (self.dir / "pricing.py").write_text("def price(order):\n    return '0.00'\n", encoding="utf-8")
        self.assertEqual(m.main(self.dir)["score"], 0)

    def test_repairs_seed_fails_correct_code_passes(self) -> None:
        m = self.check("repairs")
        m.gen.write(self.dir)
        self.assertEqual(m.main(self.dir)["score"], 0)
        for mod in m.gen.build():
            fixed = {"name": mod["name"], "fns": [dict(f, src=f["good"]) for f in mod["fns"]]}
            (self.dir / "app" / f"{mod['name']}.py").write_text(m.gen.module_source(fixed), encoding="utf-8")
        self.assertTrue(m.main(self.dir)["pass"])

    def test_check_ignores_stale_bytecode(self) -> None:
        import py_compile
        src = self.dir / "mod.py"
        src.write_text("def f():\n    return 1\n", encoding="utf-8")
        py_compile.compile(str(src), doraise=True)
        stat = src.stat()
        src.write_text("def f():\n    return 2\n", encoding="utf-8")  # same size
        os.utime(src, ns=(stat.st_atime_ns, stat.st_mtime_ns))  # same modification time
        self.assertEqual(self.check("repairs").load(src).f(), 2)

    def test_logs_reference_report_passes(self) -> None:
        task = LIB.parent / "bench" / "tasks" / "logs"
        spec = importlib.util.spec_from_file_location("logs_setup", task / "setup.py")
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        setup.main(self.dir, lines=3000)
        m = self.check("logs")
        self.assertFalse(m.main(self.dir)["pass"])
        (self.dir / "report.json").write_text(json.dumps(m.expected(self.dir / "logs" / "app.log")), encoding="utf-8")
        self.assertTrue(m.main(self.dir)["pass"])


class BenchUsageExtrasTest(StateDir):
    def test_compactions_and_peek(self) -> None:
        proj = self.dir / "proj"
        proj.mkdir()
        rows = [
            {"type": "system", "subtype": "compact_boundary", "timestamp": "2026-12-06T10:00:00Z",
             "compactMetadata": {"trigger": "auto", "preTokens": 215598, "postTokens": 16188}},
            {"type": "user", "timestamp": "2026-12-06T10:00:01Z",
             "message": {"content": "cat " + "\\".join(["Z:", "bench", "tasks"])}},
        ]
        (proj / "a.jsonl").write_bytes("\n".join(json.dumps(r) for r in rows).encode())
        old = bench.project_dir
        bench.project_dir = lambda _f: proj
        try:
            u = bench.usage(self.dir)
        finally:
            bench.project_dir = old
        self.assertEqual(u["compactions"], [{"trigger": "auto", "pre_tokens": 215598, "post_tokens": 16188}])
        self.assertTrue(u["peeked"])



NL = "\n"


def chain(*entries: dict) -> str:
    """Transcript lines with uuid and parentUuid links, in order."""
    out, prev = [], None
    for i, e in enumerate(entries):
        e = {"uuid": f"u{i}", "parentUuid": prev, "sessionId": "S", "timestamp": "2026-12-06T10:00:00Z", **e}
        prev = e["uuid"]
        out.append(json.dumps(e))
    return NL.join(out) + NL


def user(text: str) -> dict:
    return {"type": "user", "message": {"role": "user", "content": text}}


def call(mid: str, tool: str | None = None, text: str = "") -> dict:
    if tool:
        content = [{"type": "tool_use", "id": tool, "input": {"command": "ls"}}]
    else:
        content = [{"type": "text", "text": text}]
    return {"type": "assistant", "message": {"id": mid, "content": content}}


def result(tool: str) -> dict:
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool}]}}


class TranscriptTest(StateDir):
    def sample(self) -> Path:
        p = self.dir / "S.jsonl"
        p.write_bytes(chain(user("first"), call("m1", "t1"), result("t1"), call("m2", text="done one"),
                            {"type": "attachment", "attachment": {"type": "instructions"}},
                            user("second"), call("m3", "t2"), result("t2"), call("m4", text="done two")).encode())
        return p

    def test_items_pair_tool_calls_with_results(self) -> None:
        its = transcript.items(transcript.rows(self.sample()))
        self.assertEqual([(i["n"], i["kind"], len(i["uuids"])) for i in its],
                         [(1, "user", 1), (2, "tool call", 2), (3, "assistant", 1),
                          (4, "user", 1), (5, "tool call", 2), (6, "assistant", 1)])

    def test_edit_drops_items_relinks_and_inserts_note(self) -> None:
        path, new = transcript.edit(self.sample(), {1, 2, 3}, "first part done")
        rows = transcript.rows(path)
        self.assertTrue(all(r["sessionId"] == new for r in rows))
        uuids = {r["uuid"] for r in rows}
        self.assertNotIn("u1", uuids)
        self.assertNotIn("u2", uuids)
        for r in rows:
            self.assertTrue(r["parentUuid"] is None or r["parentUuid"] in uuids)
        note = next(r for r in rows if "[context note]" in str(r.get("message")))
        self.assertIsNone(note["parentUuid"])
        self.assertEqual(next(r for r in rows if r["uuid"] == "u4")["parentUuid"], note["uuid"])
        self.assertEqual(len(transcript.items(rows)), 4)

    def test_edit_without_note(self) -> None:
        path, _ = transcript.edit(self.sample(), {5}, None)
        rows = transcript.rows(path)
        self.assertEqual(next(r for r in rows if r["uuid"] == "u8")["parentUuid"], "u5")

    def test_parse_ranges(self) -> None:
        self.assertEqual(transcript.parse_ranges(["2-4", "6"], 6), {2, 3, 4, 6})
        with self.assertRaises(ValueError):
            transcript.parse_ranges(["5-9"], 6)


class ContextActionTest(StateDir):
    def compact_setup(self, works: bool) -> FakeHc:
        log = self.dir / "s.jsonl"
        log.write_text('{"type": "user"}' + chr(10), encoding="utf-8")
        state.save_json(state.meter_path("t3"), {"compacts": 0, "last": {"transcript": str(log)}})
        fake = FakeHc()
        plain = fake.__call__

        def call(*args: str) -> subprocess.CompletedProcess:
            if works and args[:3] == ("send", "t3", helper.COMPACT):
                with open(log, "a", encoding="utf-8") as f:
                    f.write('{"type": "system", "subtype": "compact_boundary"}' + chr(10))
            return plain(*args)
        fake.__call__ = call
        return fake

    def test_compact_failure_is_not_counted(self) -> None:
        fake = self.compact_setup(works=False)
        self.assertEqual(helper.run("t3", "compact", "keep it", lambda *a: fake.__call__(*a),
                                    sleep=lambda _s: None), 1)
        sends = [c for c in fake.calls if c[0] == "send"]
        self.assertIn("Compaction failed", sends[1][2])
        self.assertIn("keep it", sends[1][2])
        self.assertEqual(state.load_json(state.meter_path("t3"), {})["compacts"], 0)

    def test_compact_waits_for_late_boundary(self) -> None:
        fake = self.compact_setup(works=False)
        log = Path(state.load_json(state.meter_path("t3"), {})["last"]["transcript"])

        def late(_s: float) -> None:
            with open(log, "a", encoding="utf-8") as f:
                f.write('{"type": "system", "subtype": "compact_boundary"}' + chr(10))
        self.assertEqual(helper.run("t3", "compact", "keep it", lambda *a: fake.__call__(*a), sleep=late), 0)
        self.assertEqual(state.load_json(state.meter_path("t3"), {})["compacts"], 1)

    def test_notes_get_one_continue(self) -> None:
        self.assertEqual(helper.with_notes("H:", "a. Continue the task. "), "H: a. Continue the task.")
        self.assertEqual(helper.with_notes("H:", "a."), "H: a. Continue the task.")

    def test_compact_sends_instructions_then_seed(self) -> None:
        fake = self.compact_setup(works=True)
        self.assertEqual(helper.run("t3", "compact", "keep the repo state", lambda *a: fake.__call__(*a),
                                    sleep=lambda _s: None), 0)
        sends = [c for c in fake.calls if c[0] == "send"]
        self.assertEqual(sends[0], ("send", "t3", helper.COMPACT))
        self.assertLess(len(helper.COMPACT), 200)
        self.assertIn("Context compacted (1)", sends[1][2])
        self.assertIn("keep the repo state", sends[1][2])
        self.assertTrue(sends[1][2].endswith("keep the repo state Continue the task."))
        self.assertEqual(state.load_json(state.meter_path("t3"), {})["compacts"], 1)

    def test_edit_writes_session_relaunch_and_offset(self) -> None:
        src = TranscriptTest.sample(self)
        req = state.edit_path("t3")
        state.save_json(req, {"transcript": str(src), "drop": [1, 2, 3], "note": "x"})
        fake = FakeHc()
        self.assertEqual(helper.run("t3", "edit", str(req), fake, sleep=lambda _s: None), 0)
        new = state.load_json(state.relaunch_path("t3"), {})["resume"]
        self.assertTrue((self.dir / f"{new}.jsonl").is_file())
        meter = state.load_json(state.meter_path("t3"), {})
        self.assertEqual(meter["edits"], 1)
        self.assertEqual(meter["sessions"][new]["offset"], (self.dir / f"{new}.jsonl").stat().st_size)
        sends = [c for c in fake.calls if c[0] == "send"]
        self.assertEqual(sends[0], ("send", "t3", "/exit"))
        self.assertIn("removed items 1, 2, 3", sends[1][2])
        self.assertFalse(req.exists())
        self.assertFalse(src.exists())
        self.assertTrue((state.root() / "edit" / "t3.backup.jsonl").is_file())

    def test_unknown_mode(self) -> None:
        self.assertEqual(helper.run("t3", "bogus", "", FakeHc()), 2)

    def test_relaunch_keeps_only_session_independent_flags(self) -> None:
        self.assertEqual(launch.kept_flags(["--model", "opus", "-p", "task", "--resume", "x", "--effort", "high"]),
                         ["--model", "opus", "--effort", "high"])

    def test_money(self) -> None:
        self.assertEqual((state.money(0.0015), state.money(1.5), state.money(23.613)), ("$0.002", "$1.50", "$23.61"))

    def test_meter_line_has_cost_and_actions(self) -> None:
        t = {"turn": 3, "context": 10, "window": 100, "in": 30, "cached": 20, "out": 5, "cost": 1.5,
             "resets": 1, "compacts": 2, "edits": 3, "minutes": 1.0}
        self.assertEqual(meter.line(t), "[meter] turn 3 | context 10 / 100 | in 30 (cached 20, written 0) out 5 | "
                                        "$1.50 at API rates | resets 1, compacts 2, edits 3 | 1.0 min")

    def test_window_falls_back_to_last_line(self) -> None:
        m = state.new_meter("t9")
        m["last"] = {"window": 1_000_000}
        m["sessions"]["S"] = meter.new_session()
        self.assertEqual(meter.totals(m, "S", None, False)["window"], 1_000_000)

    def test_meter_line_marks_budget(self) -> None:
        t = {"turn": 3, "context": 10, "window": 100, "in": 30, "cached": 20, "out": 5,
             "resets": 0, "compacts": 0, "edits": 0, "minutes": 1.0}
        self.assertIn("context 10 / 100 (budget 50) |", meter.line({**t, "budget": 50}))
        self.assertIn("context 10 / 100 (OVER BUDGET 5) |", meter.line({**t, "budget": 5}))

    def test_budget_from_env_then_config(self) -> None:
        os.environ.pop("FREEBASE_BUDGET", None)
        self.assertEqual(state.budget(), state.DEFAULT_BUDGET)
        state.save_json(state.root() / "config.json", {"budget": 40000})
        self.assertEqual(state.budget(), 40000)
        os.environ["FREEBASE_BUDGET"] = "1234"
        try:
            self.assertEqual(state.budget(), 1234)
        finally:
            del os.environ["FREEBASE_BUDGET"]


class InstallTest(StateDir):
    def programs(self) -> dict:
        return json.loads((self.dir / "programs.json").read_text(encoding="utf-8"))

    def test_install_merges_and_keeps_other_entries(self) -> None:
        (self.dir / "programs.json").write_bytes(b'{"programs": {"lazygit": {"name": "Git"}}, "shells": ["xonsh"]}')
        install.install(self.dir, dry=False)
        data = self.programs()
        self.assertEqual(data["programs"]["lazygit"], {"name": "Git"})
        self.assertEqual(data["shells"], ["xonsh"])
        self.assertEqual(data["programs"]["claude-freebase"]["run"], ["freebase"])
        self.assertEqual(len(list(self.dir.glob("programs.json.bak-*"))), 1)
        self.assertTrue((self.dir / "mods" / "freebase-meter" / "main.js").is_file())

    def test_install_twice_writes_once(self) -> None:
        (self.dir / "programs.json").write_bytes(b'{"programs": {}}')
        install.install(self.dir, dry=False)
        log = install.install(self.dir, dry=False)
        self.assertTrue(any("already" in line for line in log))
        self.assertEqual(len(list(self.dir.glob("programs.json.bak-*"))), 1)

    def test_dry_run_writes_nothing(self) -> None:
        install.install(self.dir, dry=True)
        install.uninstall(self.dir, dry=True)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_uninstall(self) -> None:
        (self.dir / "programs.json").write_bytes(b'{"programs": {"lazygit": {"name": "Git"}}}')
        install.install(self.dir, dry=False)
        (self.dir / "mods" / "freebase-meter" / "jsconfig.json").write_bytes(b"{}")
        install.uninstall(self.dir, dry=False)
        self.assertEqual(self.programs()["programs"], {"lazygit": {"name": "Git"}})
        self.assertFalse((self.dir / "mods" / "freebase-meter").exists())

    def test_uninstall_keeps_mod_with_foreign_files(self) -> None:
        install.install(self.dir, dry=False)
        (self.dir / "mods" / "freebase-meter" / "notes.txt").write_bytes(b"mine")
        log = install.uninstall(self.dir, dry=False)
        self.assertTrue((self.dir / "mods" / "freebase-meter" / "notes.txt").exists())
        self.assertTrue(any("notes.txt" in line for line in log))


if __name__ == "__main__":
    unittest.main()

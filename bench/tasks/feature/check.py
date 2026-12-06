"""Score the feature task with hidden tests. Usage: check.py <run dir>. Prints one JSON object."""
import json
import os
import sys
import tempfile
import types
from pathlib import Path


def module(run: Path):
    """Compile the source text. The import system can reuse a stale .pyc."""
    path = run / "cfgparse.py"
    m = types.ModuleType("cfgparse_under_test")
    m.__file__ = str(path)
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), m.__dict__)
    return m


def files(tmp: Path, **texts: str) -> Path:
    for name, text in texts.items():
        name = name.replace("__", "/")
        name = name[:-4] + ".ini" if name.endswith("_ini") else name + ".ini"
        p = tmp / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return tmp / "main.ini"


def cases(m):
    def basic(t):
        r = m.load(files(t, main="top = 1\n# c\n ; c\n\n[S]\nKey =  v a l  \n"))
        assert r == {"": {"top": "1"}, "S": {"key": "v a l"}}, r

    def sections_case_sensitive(t):
        r = m.load(files(t, main="[a]\nx=1\n[A]\nx=2\n"))
        assert r == {"a": {"x": "1"}, "A": {"x": "2"}}, r

    def later_wins(t):
        assert m.load(files(t, main="[s]\nK=1\nk=2\n")) == {"s": {"k": "2"}}

    def empty_section_kept(t):
        assert m.load(files(t, main="[s]\n")) == {"s": {}}

    def quoted(t):
        r = m.load(files(t, main='[s]\na = "  x  "\nb = "l1\\nl2\\t\\"q\\" \\\\"\n'))
        assert r["s"] == {"a": "  x  ", "b": 'l1\nl2\t"q" \\'}, r

    def bad_escape(t):
        try:
            m.load(files(t, main='[s]\na = "\\q"\n'))
        except m.ParseError as e:
            assert e.lineno == 2, e.lineno
            return
        raise AssertionError("no ParseError")

    def bad_line(t):
        p = files(t, main="[s]\na = 1\njunk\n")
        try:
            m.load(p)
        except m.ParseError as e:
            assert e.lineno == 3 and Path(e.path).name == "main.ini", (e.lineno, e.path)
            return
        raise AssertionError("no ParseError")

    def include_in_place(t):
        r = m.load(files(t, main="a = 1\ninclude = sub/inc.ini\nb = 2\n[s]\nx = ${a}${b}\n",
                         sub__inc_ini="a = 9\nc = 3\n[s]\ny = 4\n"))
        assert r == {"": {"a": "9", "c": "3", "b": "2"}, "s": {"y": "4", "x": "92"}}, r

    def include_relative_nested(t):
        r = m.load(files(t, main="include = d/one.ini\n", d__one_ini="include = two.ini\n",
                         d__two_ini="k = deep\n"))
        assert r == {"": {"k": "deep"}}, r

    def include_error_path(t):
        try:
            m.load(files(t, main="include = inc.ini\n", inc_ini="ok = 1\nbroken\n"))
        except m.ParseError as e:
            assert e.lineno == 2 and Path(e.path).name == "inc.ini", (e.lineno, e.path)
            return
        raise AssertionError("no ParseError")

    def include_cycle(t):
        try:
            m.load(files(t, main="include = a.ini\n", a_ini="include = main.ini\n"))
        except m.CycleError:
            return
        raise AssertionError("no CycleError")

    def interp_same_then_top(t):
        r = m.load(files(t, main="g = G\n[s]\nl = L\nv = ${l}-${g}\n"))
        assert r["s"]["v"] == "L-G", r

    def interp_other_section_dotted(t):
        r = m.load(files(t, main="[a.b]\nk = 1\n[s]\nv = ${a.b.k}\n"))
        assert r["s"]["v"] == "1", r

    def interp_recursive(t):
        r = m.load(files(t, main="a = ${b}\nb = ${c}!\nc = x\n"))
        assert r[""]["a"] == "x!", r

    def interp_env(t):
        os.environ["CFG_BENCH_VAR"] = "env-ok"
        os.environ.pop("CFG_BENCH_MISSING", None)
        r = m.load(files(t, main="a = <${env:CFG_BENCH_VAR}|${env:CFG_BENCH_MISSING}>\n"))
        assert r[""]["a"] == "<env-ok|>", r

    def dollar_escape(t):
        r = m.load(files(t, main='a = $$5 and ${b}\nb = "$$x"\n'))
        assert r[""] == {"a": "$5 and $x", "b": "$x"}, r

    def interp_cycle(t):
        try:
            m.load(files(t, main="a = ${b}\nb = ${a}\n"))
        except m.CycleError:
            return
        raise AssertionError("no CycleError")

    def interp_missing(t):
        try:
            m.load(files(t, main="a = ${nope}\n"))
        except KeyError:
            return
        raise AssertionError("no KeyError")

    def interp_after_include_override(t):
        r = m.load(files(t, main="v = ${x}\ninclude = inc.ini\n", inc_ini="x = late\n"))
        assert r[""]["v"] == "late", r

    return [basic, sections_case_sensitive, later_wins, empty_section_kept, quoted, bad_escape, bad_line,
            include_in_place, include_relative_nested, include_error_path, include_cycle,
            interp_same_then_top, interp_other_section_dotted, interp_recursive, interp_env, dollar_escape,
            interp_cycle, interp_missing, interp_after_include_override]


def main(run: Path) -> dict:
    try:
        m = module(run)
    except Exception as e:
        return {"pass": False, "score": 0, "max": 19, "detail": f"import failed: {e!r}"}
    tests = cases(m)
    failed = []
    for case in tests:
        with tempfile.TemporaryDirectory() as d:
            try:
                case(Path(d))
            except Exception as e:
                failed.append(f"{case.__name__}: {type(e).__name__} {str(e)[:120]}")
    score = len(tests) - len(failed)
    return {"pass": not failed, "score": score, "max": len(tests), "detail": "; ".join(failed) or "all passed"}


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]))))

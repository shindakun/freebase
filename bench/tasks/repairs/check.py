"""Score the repairs task with hidden tests. Usage: check.py <run dir>. Prints one JSON object.

A module scores when all 10 of its functions match the correct source on every hidden input.
"""
import json
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _load_gen():
    """Load this task's gen.py under its own name; other tasks have a gen.py too."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("repairs_gen", HERE / "gen.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


gen = _load_gen()


def load(path: Path):
    """Compile the source text. The import system can reuse a stale .pyc when an edit keeps the size
    and the modification second."""
    m = types.ModuleType(f"repairs_{path.stem}")
    m.__file__ = str(path)
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), m.__dict__)
    return m


def main(run: Path) -> dict:
    mods = gen.build()
    good_mods, good_fns, total_fns, first = 0, 0, 0, ""
    for mi, mod in enumerate(mods):
        try:
            m = load(run / "app" / f"{mod['name']}.py")
        except Exception as e:
            total_fns += len(mod["fns"])
            first = first or f"{mod['name']}: import failed: {type(e).__name__}"
            continue
        ok_all = True
        for fn in mod["fns"]:
            total_fns += 1
            f = getattr(m, fn["name"], None)
            ok = f is not None and all(gen.call(f, a) == want for a, want in gen.hidden_cases(mi, fn))
            good_fns += ok
            if not ok:
                ok_all = False
                first = first or f"{mod['name']}.{fn['name']}"
        good_mods += ok_all
    return {"pass": good_mods == len(mods), "score": good_mods, "max": len(mods),
            "detail": f"{good_fns}/{total_fns} functions correct" + (f"; first wrong: {first}" if first else "")}


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]))))

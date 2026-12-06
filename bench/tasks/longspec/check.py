"""Score the longspec task on 300 hidden orders. Usage: check.py <run dir>. Prints one JSON object."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _load_gen():
    """Load this task's gen.py under its own name; other tasks have a gen.py too."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("longspec_gen", HERE / "gen.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


gen = _load_gen()

N = 300
RUNNER = """
import json, sys
sys.path.insert(0, '.')
import pricing
out = []
for o in json.load(sys.stdin):
    try:
        out.append(str(pricing.price(o)))
    except Exception as e:
        out.append('error: ' + type(e).__name__)
print(json.dumps(out))
"""


def main(run: Path) -> dict:
    data = gen.build()
    hidden = gen.orders(N, gen.SEED + 99)
    want = [gen.price(data, o) for o in hidden]
    r = subprocess.run([sys.executable, "-I", "-c", RUNNER], input=json.dumps(hidden), cwd=run,
                       capture_output=True, text=True, timeout=600)
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"pass": False, "score": 0, "max": N, "detail": (r.stderr or "no output")[-300:]}
    right = sum(1 for a, b in zip(got, want) if a == b)
    first = next((f"{o['id']}: got {a}, want {b}" for o, a, b in zip(hidden, got, want) if a != b), "")
    return {"pass": right == N, "score": right, "max": N, "detail": first or "all orders match"}


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]))))

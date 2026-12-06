"""Score the bugfix task. Usage: check.py <run dir>. Prints one JSON object."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SEED = Path(__file__).resolve().parent / "seed"
TOTAL = 15


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def main(run: Path) -> dict:
    test_file = Path("tests") / "test_textstats.py"
    unchanged = digest(run / test_file) == digest(SEED / test_file)
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                       cwd=run, capture_output=True, text=True, timeout=120)
    bad = sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", r.stderr))
    ran = re.search(r"Ran (\d+) test", r.stderr)
    passed = int(ran.group(1)) - bad if ran else 0
    last = (r.stderr.strip().splitlines() or [""])[-1]
    return {"pass": r.returncode == 0 and unchanged and passed == TOTAL, "score": passed, "max": TOTAL,
            "detail": f"tests unchanged: {unchanged}; {last}"}


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]))))

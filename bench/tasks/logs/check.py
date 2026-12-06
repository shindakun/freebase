"""Score the logs task. Usage: check.py <run dir>. Prints one JSON object."""
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (.*)$")


def expected(log: Path) -> dict:
    total, errors, lat, users = 0, defaultdict(Counter), defaultdict(list), Counter()
    for raw in log.read_text(encoding="utf-8").splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        f = dict(p.split("=", 1) for p in m.group(2).split() if "=" in p)
        if "endpoint" not in f or "latency_ms" not in f:
            continue
        total += 1
        lat[f["endpoint"]].append(int(f["latency_ms"]))
        if f.get("level") == "ERROR":
            errors[m.group(1)[:13]][f["code"]] += 1
            users[f["user"]] += 1
    p95 = {}
    for ep, vals in lat.items():
        vals.sort()
        p95[ep] = vals[math.ceil(0.95 * len(vals)) - 1]
    top = sorted(users.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {"total_requests": total,
            "errors_by_hour": {h: dict(c) for h, c in errors.items()},
            "p95_latency_by_endpoint": p95,
            "top_users_by_errors": [list(kv) for kv in top]}


def main(run: Path) -> dict:
    want = expected(run / "logs" / "app.log")
    try:
        got = json.loads((run / "report.json").read_text(encoding="utf-8"))
    except Exception as e:
        return {"pass": False, "score": 0, "max": 4, "detail": f"report.json: {e!r}"}
    wrong = [k for k in want if got.get(k) != want[k]]
    return {"pass": not wrong, "score": 4 - len(wrong), "max": 4,
            "detail": f"wrong: {', '.join(wrong)}" if wrong else "all keys match"}


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]))))

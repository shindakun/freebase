"""Generate logs/app.log in a run folder. Usage: setup.py <run dir>. Deterministic."""
import random
import sys
import time
from pathlib import Path

ENDPOINTS = ["/api/orders", "/api/users", "/api/cart", "/api/search", "/api/pay", "/health", "/api/items/{id}"]
CODES = ["E1001", "E1042", "E2003", "E3100", "E4040", "E5000"]
LEVELS = ["INFO"] * 90 + ["WARN"] * 6 + ["ERROR"] * 4


def main(run: Path, lines: int = 200_000) -> None:
    rnd = random.Random(20261206)
    out = run / "logs" / "app.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        t = 1796043600  # 2026-11-30T13:00:00Z
        for _ in range(lines):
            t += rnd.choice((0, 0, 0, 1))
            ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
            level = rnd.choice(LEVELS)
            ep = rnd.choice(ENDPOINTS)
            lat = int(rnd.lognormvariate(4.2 + ENDPOINTS.index(ep) * 0.15, 0.6))
            fields = [f"level={level}", f"endpoint={ep}", f"latency_ms={lat}", f"user=u{rnd.randint(1, 400):03d}"]
            if level == "ERROR":
                fields.append(f"code={rnd.choice(CODES)}")
            rnd.shuffle(fields)
            roll = rnd.random()
            if roll < 0.004:
                f.write(f"{ts} level={level} msg=heartbeat\n")
                continue
            if roll < 0.008:
                f.write(f"{ts[:-1]} {' '.join(fields)}\n")
                continue
            if roll < 0.012:
                f.write(f"garbage {' '.join(fields)}\n")
                continue
            f.write(f"{ts} {' '.join(fields)}\n")
            if level == "ERROR" and rnd.random() < 0.5:
                for i in range(rnd.randint(2, 6)):
                    f.write(f"    at frame{i} endpoint=/api/fake latency_ms=999999 level=ERROR code=E9999\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

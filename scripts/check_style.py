"""Style checks for text files. Run: python -I scripts/check_style.py

- No em dashes (U+2014) in any text file.
- Python lines are at most 120 characters.
- Text files end with a newline.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".cmd", ".js", ""}
SKIP = {".git", "__pycache__"}
GENERATED = {"jsconfig.json"}  # herdr-app check writes these into mod folders; .gitignore excludes them
EM_DASH = chr(0x2014)


def files() -> list[Path]:
    out = []
    for p in ROOT.rglob("*"):
        if p.name in GENERATED or p.name.endswith(".d.ts"):
            continue
        if p.is_file() and not SKIP & set(p.relative_to(ROOT).parts) and p.suffix in SUFFIXES:
            out.append(p)
    return sorted(out)


def check(p: Path) -> list[str]:
    rel = p.relative_to(ROOT).as_posix()
    try:
        text = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return []
    errors = []
    for n, line in enumerate(text.splitlines(), 1):
        if EM_DASH in line:
            errors.append(f"{rel}:{n}: em dash")
        if p.suffix == ".py" and len(line) > 120:
            errors.append(f"{rel}:{n}: line longer than 120 characters")
    if text and not text.endswith("\n"):
        errors.append(f"{rel}: no newline at end of file")
    return errors


def main() -> int:
    errors = [e for p in files() for e in check(p)]
    for e in errors:
        print(e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

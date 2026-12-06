"""Install Freebase into Herdr.

Usage: python -I install.py [--dry-run] [--uninstall] [--app-home DIR]

Install:
  1. Merges herdr/programs.json into <app home>/programs.json. Other entries
     stay. A backup of the old file is written first.
  2. Copies mods/freebase-meter to <app home>/mods/freebase-meter.
  3. Prints the PATH entry for bin/. PATH is not changed.

Uninstall removes the programs entry and the mod.
The app home is HERDR_APP_HOME, else ~/.config/herdr-app.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent
MOD = "freebase-meter"
# Herdr writes these into every mod folder.
APP_WRITTEN = ("jsconfig.json", "gpui-kit.d.ts", "herdr.d.ts")


def app_home(arg: str | None) -> Path:
    return Path(arg or os.environ.get("HERDR_APP_HOME") or Path.home() / ".config" / "herdr-app")


def our_programs() -> dict:
    return json.loads((REPO / "herdr" / "programs.json").read_text(encoding="utf-8"))["programs"]


def read_programs(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"{path}: expected a JSON object")
    return data


def write_programs(path: Path, data: dict, dry: bool, log: list[str]) -> None:
    if path.exists():
        backup = path.with_name(f"{path.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        log.append(f"backup {path} -> {backup.name}")
        if not dry:
            shutil.copyfile(path, backup)
    log.append(f"write {path}")
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def install(home: Path, dry: bool) -> list[str]:
    log: list[str] = []
    path = home / "programs.json"
    data = read_programs(path)
    programs = data.setdefault("programs", {})
    ours = our_programs()
    if all(programs.get(k) == v for k, v in ours.items()):
        log.append(f"programs entry already in {path}")
    else:
        programs.update(ours)
        write_programs(path, data, dry, log)

    src, dst = REPO / "mods" / MOD, home / "mods" / MOD
    log.append(f"copy {src} -> {dst}")
    if not dry:
        dst.mkdir(parents=True, exist_ok=True)
        for f in src.iterdir():
            if f.is_file() and f.name not in APP_WRITTEN and not f.name.endswith(".d.ts"):
                shutil.copyfile(f, dst / f.name)

    log.append(f"add to PATH: {REPO / 'bin'}")
    return log


def uninstall(home: Path, dry: bool) -> list[str]:
    log: list[str] = []
    path = home / "programs.json"
    data = read_programs(path)
    programs = data.get("programs") or {}
    keys = [k for k in our_programs() if k in programs]
    if keys:
        for k in keys:
            del programs[k]
        write_programs(path, data, dry, log)
    else:
        log.append(f"no programs entry in {path}")

    dst = home / "mods" / MOD
    if dst.exists():
        mine = {f.name for f in (REPO / "mods" / MOD).iterdir()} | set(APP_WRITTEN)
        foreign = [f.name for f in dst.iterdir() if f.name not in mine]
        if foreign:
            log.append(f"keep {dst}: it holds files Freebase did not install: {', '.join(sorted(foreign))}")
        else:
            log.append(f"remove {dst}")
            if not dry:
                shutil.rmtree(dst)
    log.append(f"remove from PATH: {REPO / 'bin'}")
    return log


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="Install Freebase into Herdr.")
    p.add_argument("--dry-run", action="store_true", help="print the changes, write nothing")
    p.add_argument("--uninstall", action="store_true", help="remove the programs entry and the mod")
    p.add_argument("--app-home", help="Herdr app home (default: HERDR_APP_HOME or ~/.config/herdr-app)")
    args = p.parse_args(argv)
    home = app_home(args.app_home)
    log = (uninstall if args.uninstall else install)(home, args.dry_run)
    prefix = "would " if args.dry_run else ""
    for line in log:
        print(prefix + line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

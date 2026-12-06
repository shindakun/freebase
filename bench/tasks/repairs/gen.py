"""Generator for the repairs task. Deterministic.

40 modules in a package, 10 functions each, 2 of them with a planted bug.
Visible tests use large inputs and print full diffs. Hidden tests compare each
function with the correct source on random inputs.
"""
from __future__ import annotations

import random
from pathlib import Path

import templates as T

SEED = 20261207
MODULES = 40
PER_MODULE = 10
BUGGY = 2
VISIBLE = 3
HIDDEN = 12
DOMAINS = ["billing", "shipping", "catalog", "returns", "pricing", "ledger", "payroll", "audit", "intake",
           "routing", "loyalty", "refunds", "stock", "orders", "vendors", "quotes", "fleet", "claims", "metering",
           "permits", "tickets", "rentals", "grants", "surveys", "rosters", "events", "parcels", "assets",
           "leases", "rebates", "budgets", "tariffs", "warranty", "dispatch", "settlement", "forecast",
           "reorder", "transfers", "taxes", "invoices"]


def compile_fn(src: str, name: str):
    ns: dict = {}
    exec(src, ns)
    return ns[name]


def call(fn, args):
    try:
        return ("ok", fn(*[list(a) if isinstance(a, list) else a for a in args]))
    except Exception as e:
        return ("error", type(e).__name__)


def build() -> list[dict]:
    r = random.Random(SEED)
    mods = []
    for mi in range(MODULES):
        picks = r.sample(T.T, PER_MODULE)
        buggy = set(r.sample(range(PER_MODULE), BUGGY))
        fns = []
        for fi, t in enumerate(picks):
            nm = T.names(r)
            good = t["src"].format(**nm)
            src = good
            if fi in buggy:
                old, new = r.choice(t["muts"])
                src = good.replace(old.format(**nm), new.format(**nm), 1)
            fns.append({"name": t["name"], "doc": t["doc"], "good": good, "src": src, "gen": t["gen"],
                        "buggy": fi in buggy})
        mods.append({"name": f"m{mi + 1:02d}_{DOMAINS[mi]}", "fns": fns})
    return mods


def visible_cases(r: random.Random, fn: dict) -> list[tuple]:
    """VISIBLE cases with expected results from the correct source. A buggy function fails at least one."""
    good = compile_fn(fn["good"], fn["name"])
    bad = compile_fn(fn["src"], fn["name"])
    cases = []
    tries = 0
    while len(cases) < VISIBLE:
        tries += 1
        args = fn["gen"](r)
        want = call(good, args)
        if want[0] != "ok":
            continue
        exposes = call(bad, args) != want
        need_exposing = fn["buggy"] and len(cases) == VISIBLE - 1 and not any(c[2] for c in cases)
        if need_exposing and not exposes and tries < 500:
            continue
        cases.append((args, want[1], exposes))
    if fn["buggy"] and not any(c[2] for c in cases):
        raise AssertionError(f"no visible case exposes {fn['name']}")
    return cases


def module_source(mod: dict) -> str:
    imports, bodies = set(), []
    for fn in mod["fns"]:
        lines = fn["src"].splitlines()
        imports.update(ln for ln in lines if ln.startswith(("import ", "from ")))
        body = [ln for ln in lines if not ln.startswith(("import ", "from "))]
        while body and not body[0].strip():
            body.pop(0)
        head, rest = body[0], body[1:]
        bodies.append("\n".join([head, f'    """{fn["doc"]}"""', *rest]))
    domain = mod["name"].split("_", 1)[1]
    return (f'"""Helpers for the {domain} service."""\n' + "\n".join(sorted(imports)) + "\n\n\n"
            + "\n\n\n".join(bodies) + "\n")


def test_source(mod: dict, r: random.Random) -> str:
    out = ["import unittest", "", f"from app.{mod['name']} import " + ", ".join(f["name"] for f in mod["fns"]),
           "", "", f"class Test{mod['name'].title().replace('_', '')}(unittest.TestCase):",
           "    maxDiff = None", ""]
    for fn in mod["fns"]:
        for i, (args, want, _x) in enumerate(visible_cases(r, fn)):
            out.append(f"    def test_{fn['name']}_{i}(self):")
            out.append(f"        self.assertEqual({fn['name']}(*{args!r}), {want!r})")
            out.append("")
    out += ["", 'if __name__ == "__main__":', "    unittest.main()", ""]
    return "\n".join(out)


def write(run: Path) -> None:
    r = random.Random(SEED + 1)
    app, tests = run / "app", run / "tests"
    app.mkdir(parents=True, exist_ok=True)
    tests.mkdir(parents=True, exist_ok=True)
    (app / "__init__.py").write_text("", encoding="utf-8")
    (tests / "__init__.py").write_text("", encoding="utf-8")
    for mod in build():
        (app / f"{mod['name']}.py").write_text(module_source(mod), encoding="utf-8", newline="\n")
        (tests / f"test_{mod['name']}.py").write_text(test_source(mod, r), encoding="utf-8", newline="\n")


def hidden_cases(mod_index: int, fn: dict) -> list[tuple]:
    r = random.Random(SEED + 1000 + mod_index * 31 + sum(map(ord, fn["name"])))
    good = compile_fn(fn["good"], fn["name"])
    out = []
    while len(out) < HIDDEN:
        args = fn["gen"](r)
        want = call(good, args)
        if want[0] == "ok":
            out.append((args, want))
    return out

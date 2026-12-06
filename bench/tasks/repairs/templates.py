"""Function templates for the repairs task.

Each template has correct source with {placeholders} for local names, two
mutations (old, new) that plant a bug, and an input generator. Placeholders
get different names in each module, so a fix in one module does not apply
to another by text replacement.
"""
from __future__ import annotations

import random

T: list[dict] = []


def template(name, doc, src, muts, gen):
    T.append({"name": name, "doc": doc, "src": src, "muts": muts, "gen": gen})


def ints(r, lo=-50, hi=50, n=(40, 140)):
    return [r.randint(lo, hi) for _ in range(r.randint(*n))]


template("clamp_all", "Clamp every value into [lo, hi].",
         "def clamp_all({xs}, lo, hi):\n    return [max(lo, min({v}, hi)) for {v} in {xs}]\n",
         [("max(lo, min({v}, hi))", "min(lo, max({v}, hi))"), ("min({v}, hi)", "min({v}, hi - 1)")],
         lambda r: (ints(r), -10, r.randint(5, 30)))

template("moving_average", "Averages of each window of k consecutive values, rounded to 6 places.",
         "def moving_average({xs}, k):\n    {out} = []\n    for {i} in range(len({xs}) - k + 1):\n"
         "        {out}.append(round(sum({xs}[{i}:{i} + k]) / k, 6))\n    return {out}\n",
         [("range(len({xs}) - k + 1)", "range(len({xs}) - k)"), ("{xs}[{i}:{i} + k]", "{xs}[{i}:{i} + k - 1]")],
         lambda r: (ints(r), r.randint(2, 7)))

template("parse_duration", "Seconds in a duration such as '1h30m15s'. Units h, m, s; numbers of any length.",
         "import re\n\ndef parse_duration({s}):\n    {total} = 0\n"
         "    for {n}, {u} in re.findall(r\"(\\d+)([hms])\", {s}):\n"
         "        {total} += int({n}) * {{\"h\": 3600, \"m\": 60, \"s\": 1}}[{u}]\n    return {total}\n",
         [("\"m\": 60", "\"m\": 100"), ("(\\d+)([hms])", "(\\d)([hms])")],
         lambda r: ("".join(f"{r.randint(1, 120)}{u}" for u in r.sample("hms", r.randint(1, 3))),))

template("dedupe", "Values in first-seen order, each once.",
         "def dedupe({xs}):\n    {seen} = set()\n    {out} = []\n    for {v} in {xs}:\n"
         "        if {v} not in {seen}:\n            {seen}.add({v})\n"
         "            {out}.append({v})\n    return {out}\n",
         [("    return {out}\n", "    return sorted({out})\n"), ("{seen}.add({v})\n            ", "")],
         lambda r: (ints(r, 0, 30),))

template("chunk", "Consecutive pieces of length n; the last piece may be shorter.",
         "def chunk({xs}, n):\n    return [{xs}[{i}:{i} + n] for {i} in range(0, len({xs}), n)]\n",
         [("range(0, len({xs}), n)", "range(0, len({xs}) - n + 1, n)"), ("{xs}[{i}:{i} + n]", "{xs}[{i}:{i} + n - 1]")],
         lambda r: (ints(r), r.choice((3, 4, 6, 7))))

template("median", "Median; for an even count, the mean of the two middle values.",
         "def median({xs}):\n    {s} = sorted({xs})\n    {m} = len({s}) // 2\n    if len({s}) % 2:\n"
         "        return {s}[{m}]\n    return ({s}[{m} - 1] + {s}[{m}]) / 2\n",
         [("({s}[{m} - 1] + {s}[{m}]) / 2", "{s}[{m}]"), ("{s} = sorted({xs})", "{s} = list({xs})")],
         lambda r: (ints(r, n=(40, 41)) if r.random() < 0.5 else ints(r, n=(41, 42)),))

template("rle", "Run-length encoding as a list of [char, count].",
         "def rle({s}):\n    {out} = []\n    for {c} in {s}:\n        if {out} and {out}[-1][0] == {c}:\n"
         "            {out}[-1][1] += 1\n        else:\n            {out}.append([{c}, 1])\n    return {out}\n",
         [("    return {out}\n", "    return {out}[:-1]\n"), ("{out}.append([{c}, 1])", "{out}.append([{c}, 0])")],
         lambda r: ("".join(r.choice("aab") * r.randint(1, 4) for _ in range(r.randint(20, 60))),))

template("roman", "Roman numeral for 1..3999 with subtractive forms.",
         "def roman({n}):\n    {out} = \"\"\n"
         "    for {v}, {sym} in [(1000, \"M\"), (900, \"CM\"), (500, \"D\"), (400, \"CD\"),"
         " (100, \"C\"), (90, \"XC\"), (50, \"L\"), (40, \"XL\"), (10, \"X\"), (9, \"IX\"), (5, \"V\"), (4, \"IV\"),"
         " (1, \"I\")]:\n        while {n} >= {v}:\n"
         "            {out} += {sym}\n            {n} -= {v}\n    return {out}\n",
         [(" (4, \"IV\"),", ""), ("(90, \"XC\")", "(90, \"LXL\")")],
         lambda r: (r.choice((r.randint(1, 3999), r.choice((4, 9, 14, 19, 49, 90, 94, 99, 444, 1994)))),))

template("luhn_valid", "Luhn checksum test on a digit string.",
         "def luhn_valid({s}):\n    {total} = 0\n"
         "    for {i}, {d} in enumerate(reversed({s})):\n        {k} = int({d})\n"
         "        if {i} % 2 == 1:\n            {k} *= 2\n            if {k} > 9:\n                {k} -= 9\n"
         "        {total} += {k}\n    return {total} % 10 == 0\n",
         [("{i} % 2 == 1", "{i} % 2 == 0"), ("{k} -= 9", "{k} -= 10")],
         lambda r: ("".join(str(r.randint(0, 9)) for _ in range(r.randint(8, 19))),))

template("merge_intervals", "Merge overlapping or touching [start, end] intervals; result sorted.",
         "def merge_intervals({iv}):\n    {out} = []\n    for {a}, {b} in sorted({iv}):\n"
         "        if {out} and {a} <= {out}[-1][1]:\n            {out}[-1][1] = max({out}[-1][1], {b})\n"
         "        else:\n            {out}.append([{a}, {b}])\n    return {out}\n",
         [("{a} <= {out}[-1][1]", "{a} < {out}[-1][1]"), ("sorted({iv})", "{iv}")],
         lambda r: ([sorted((r.randint(0, 200), r.randint(0, 200))) for _ in range(r.randint(20, 60))],))

template("wrap", "Greedy word wrap: lines of at most width characters, words split on spaces.",
         "def wrap({s}, width):\n    {lines} = []\n    {cur} = \"\"\n    for {w} in {s}.split():\n"
         "        if {cur} and len({cur}) + 1 + len({w}) <= width:\n            {cur} += \" \" + {w}\n"
         "        elif {cur}:\n            {lines}.append({cur})\n            {cur} = {w}\n        else:\n"
         "            {cur} = {w}\n    if {cur}:\n        {lines}.append({cur})\n    return {lines}\n",
         [("len({cur}) + 1 + len({w}) <= width", "len({cur}) + 1 + len({w}) < width"),
          ("    if {cur}:\n        {lines}.append({cur})\n", "")],
         lambda r: (" ".join("".join(r.choice("abcdefgh") for _ in range(r.randint(1, 9)))
                             for _ in range(r.randint(30, 90))), r.randint(12, 30)))

template("histogram",
         "Counts of xs in bins equal-width bins over [lo, hi]; hi goes in the last bin; others outside skipped.",
         "def histogram({xs}, bins, lo, hi):\n    {h} = [0] * bins\n    for {v} in {xs}:\n"
         "        if {v} < lo or {v} > hi:\n            continue\n"
         "        {j} = bins - 1 if {v} == hi else int(({v} - lo) * bins / (hi - lo))\n"
         "        {h}[{j}] += 1\n    return {h}\n",
         [("bins - 1 if {v} == hi else ", ""), ("{v} < lo or {v} > hi", "{v} < lo or {v} >= hi")],
         lambda r: (ints(r, -20, 40) + [30, 30], r.randint(4, 9), -10, 30))

template("levenshtein", "Edit distance with unit costs.",
         "def levenshtein({a}, {b}):\n    {prev} = list(range(len({b}) + 1))\n    for {i}, {ca} in enumerate({a}, 1):\n"
         "        {cur} = [{i}]\n        for {j}, {cb} in enumerate({b}, 1):\n"
         "            {cur}.append(min({prev}[{j}] + 1, {cur}[-1] + 1, {prev}[{j} - 1] + ({ca} != {cb})))\n"
         "        {prev} = {cur}\n    return {prev}[-1]\n",
         [("({ca} != {cb})", "2 * ({ca} != {cb})"), ("{cur} = [{i}]", "{cur} = [{i} - 1]")],
         lambda r: ("".join(r.choice("abcd") for _ in range(r.randint(5, 25))),
                    "".join(r.choice("abcd") for _ in range(r.randint(5, 25)))))

template("camel_to_snake", "CamelCase to snake_case; an acronym stays one word (HTTPServer -> http_server).",
         "import re\n\ndef camel_to_snake({s}):\n    {s} = re.sub(r\"([A-Z]+)([A-Z][a-z])\", r\"\\1_\\2\", {s})\n"
         "    {s} = re.sub(r\"([a-z0-9])([A-Z])\", r\"\\1_\\2\", {s})\n    return {s}.lower()\n",
         [("    {s} = re.sub(r\"([A-Z]+)([A-Z][a-z])\", r\"\\1_\\2\", {s})\n", ""),
          ("([a-z0-9])([A-Z])", "([a-z])([A-Z])")],
         lambda r: ("".join(r.choice(["HTTP", "Json", "Server", "Id", "Url2", "Parse", "XML", "Item", "V2", "Load"])
                            for _ in range(r.randint(2, 5))),))

template("top_k", "The k most frequent values as [value, count], by count descending, then value ascending.",
         "from collections import Counter\n\ndef top_k({xs}, k):\n    {c} = Counter({xs})\n"
         "    return [[{v}, {n}] for {v}, {n} in sorted({c}.items(), key=lambda {p}: (-{p}[1], {p}[0]))[:k]]\n",
         [("key=lambda {p}: (-{p}[1], {p}[0])", "key=lambda {p}: -{p}[1]"), ("[:k]", "[:k - 1]")],
         lambda r: (ints(r, 0, 12), r.randint(3, 6)))

template("business_days", "Weekdays (Monday to Friday) in [start, end), dates as YYYY-MM-DD.",
         "import datetime\n\ndef business_days(start, end):\n    {d} = datetime.date.fromisoformat(start)\n"
         "    {e} = datetime.date.fromisoformat(end)\n    {n} = 0\n    while {d} < {e}:\n"
         "        if {d}.weekday() < 5:\n            {n} += 1\n"
         "        {d} += datetime.timedelta(days=1)\n    return {n}\n",
         [("{d}.weekday() < 5", "{d}.weekday() < 6"), ("while {d} < {e}", "while {d} <= {e}")],
         lambda r: (f"2026-{r.randint(1, 6):02d}-{r.randint(1, 28):02d}",
                    f"2026-{r.randint(7, 12):02d}-{r.randint(1, 28):02d}"))

template("percent_change", "Percent change from a to b, rounded to 4 places.",
         "def percent_change({a}, {b}):\n    return round(({b} - {a}) / {a} * 100, 4)\n",
         [("/ {a} * 100", "/ {b} * 100"), ("round(({b} - {a})", "round(({a} - {b})")],
         lambda r: (r.randint(1, 500), r.randint(1, 500)))

template("leftmost", "Index of the first occurrence of x in sorted xs, or -1.",
         "def leftmost({xs}, x):\n    {lo}, {hi} = 0, len({xs})\n"
         "    while {lo} < {hi}:\n        {mid} = ({lo} + {hi}) // 2\n"
         "        if {xs}[{mid}] < x:\n            {lo} = {mid} + 1\n        else:\n            {hi} = {mid}\n"
         "    return {lo} if {lo} < len({xs}) and {xs}[{lo}] == x else -1\n",
         [("if {xs}[{mid}] < x:", "if {xs}[{mid}] <= x:"), ("{lo} = {mid} + 1", "{lo} = {mid} + 2")],
         lambda r: (sorted(ints(r, 0, 60)), r.randint(0, 60)))

LOCALS = ["xs", "v", "out", "i", "s", "total", "n", "u", "seen", "m", "c", "sym", "k", "d", "iv", "a", "b",
          "lines", "cur", "w", "h", "j", "prev", "ca", "cb", "p", "e", "lo", "hi", "mid"]
POOL = {
    "xs": ["xs", "values", "items", "data", "seq", "nums"], "v": ["v", "x", "item", "val", "elem"],
    "out": ["out", "result", "acc", "res", "collected"], "i": ["i", "idx", "pos", "start_at"],
    "s": ["s", "text", "raw", "src", "word"], "total": ["total", "acc_sum", "running", "tally"],
    "n": ["n", "num", "count", "amount"], "u": ["u", "unit", "suffix"], "seen": ["seen", "visited", "known"],
    "m": ["m", "mid_idx", "half"], "c": ["c", "ch", "char", "counts"], "sym": ["sym", "glyph", "letters"],
    "k_": ["k_"], "d": ["d", "day", "cursor"], "iv": ["iv", "spans", "ranges"], "a": ["a", "left", "first"],
    "b": ["b", "right", "second"], "lines": ["lines", "rows", "out_lines"], "cur": ["cur", "line", "row"],
    "w": ["w", "token", "word_"], "h": ["h", "hist", "buckets"], "j": ["j", "slot", "bin_idx"],
    "prev": ["prev", "above", "last_row"], "ca": ["ca", "left_ch"], "cb": ["cb", "right_ch"],
    "p": ["p", "pair", "kv"], "e": ["e", "stop", "end_day"], "lo": ["lo", "low", "left_i"],
    "hi": ["hi", "high", "right_i"], "mid": ["mid", "middle", "probe"],
}


def names(r: random.Random) -> dict:
    out = {k: r.choice(v) for k, v in POOL.items()}
    out["k"] = r.choice(["k", "digit", "dv"])
    return out

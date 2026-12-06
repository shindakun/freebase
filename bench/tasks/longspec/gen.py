"""Generator and reference model for the longspec task. Deterministic.

The spec is a set of chapters in Markdown. Each chapter states one item. The
subject of a rule sits in the chapter's opening paragraph; its figures sit in a
later paragraph. Filler paragraphs and rejected proposals surround both.
"""
from __future__ import annotations

import csv
import json
import random
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

SEED = 20261206
CATEGORIES = ["hardware", "textiles", "glassware", "paper goods", "garden tools", "lighting", "ceramics",
              "cables", "furniture parts", "kitchenware", "fasteners", "signage"]
REGIONS = ["Northmark", "Eastvale", "Southreach", "Westfold", "Highcombe", "Lowmere", "Ashby", "Corran"]
TIERS = ["bronze", "silver", "gold", "platinum"]
COUPONS = ["SPRING10", "WELCOME", "LOYAL25", "BULKBUY", "FIRSTRUN", "OFFSEASON"]
CHAPTERS = 140
FILL = 28  # sentences per filler paragraph; sets the spec size

WORDS = ("committee working group delegate review session draft clause schedule ledger consignment depot "
         "carrier tariff register archive minute motion annex procedure council inspector auditor warehouse "
         "manifest invoice dispatch supplier customer account period quarter season convention practice "
         "record notice member chair secretary panel petition hearing appeal treasury office board").split()
VERBS = ("noted reviewed considered recorded discussed confirmed examined deferred circulated summarized "
         "adopted revisited compared reconciled described clarified questioned endorsed").split()
ADJ = ("earlier later regional annual informal formal provisional standing interim general detailed brief "
       "lengthy separate joint routine").split()


def sentence(r: random.Random) -> str:
    def w() -> str:
        return r.choice(WORDS)
    forms = [
        f"The {r.choice(ADJ)} {w()} {r.choice(VERBS)} the {w()} of the {w()} at some length",
        f"Several members of the {w()} {r.choice(VERBS)} how the {w()} relates to the {r.choice(ADJ)} {w()}",
        f"A {r.choice(ADJ)} {w()} from the {w()} was {r.choice(VERBS)} without objection",
        f"The {w()} {r.choice(VERBS)} that each {w()} keeps its own {w()} for the {r.choice(ADJ)} {w()}",
        f"In the {r.choice(ADJ)} {w()}, the {w()} and the {w()} were {r.choice(VERBS)} together",
        f"No member {r.choice(VERBS)} the {w()} further, and the {w()} moved to the next {w()}",
    ]
    return r.choice(forms) + "."


def filler(r: random.Random, n: int) -> str:
    return " ".join(sentence(r) for _ in range(n))


def decoy(r: random.Random) -> str:
    p = r.randint(2, 19)
    forms = [
        f"During consultation, one delegate proposed that {r.choice(CATEGORIES)} goods should fall by {p} percent; "
        "the proposal did not pass and has no effect.",
        f"An earlier edition taxed the {r.choice(REGIONS)} region at {p} percent. That edition is repealed.",
        f"A petition asked for a {p} percent reduction for the {r.choice(TIERS)} tier. The board declined it.",
    ]
    return r.choice(forms)


def build() -> dict:
    r = random.Random(SEED)
    catalog = []
    for i in range(60):
        cat = CATEGORIES[i % len(CATEGORIES)]
        catalog.append({"sku": f"SKU-{i + 1:03d}", "category": cat,
                        "unit_price": f"{r.randint(150, 25000) / 100:.2f}",
                        "unit_weight_kg": f"{r.randint(1, 400) / 10:.1f}"})
    rules: dict[int, dict] = {}
    chapters: list[dict] = [{"kind": "order"}, {"kind": "floor"}, {"kind": "rounding"}]
    for region in REGIONS:
        chapters.append({"kind": "tax", "region": region, "rate": r.randint(3, 22)})
    kinds = ["LP"] * 30 + ["LF"] * 18 + ["OR"] * 14 + ["OT"] * 12 + ["OC"] * 8 + ["OW"] * 8
    r.shuffle(kinds)
    for k in kinds:
        sign = r.choice((-1, -1, 1))
        rule = {"kind": k}
        if k == "LP":
            rule.update(category=r.choice(CATEGORIES), qty=r.randint(2, 15), pct=sign * r.randint(1, 18))
        elif k == "LF":
            rule.update(category=r.choice(CATEGORIES), weight=r.randint(5, 35), fee=f"{r.randint(25, 900) / 100:.2f}")
        elif k == "OR":
            rule.update(region=r.choice(REGIONS), pct=sign * r.randint(1, 12))
        elif k == "OT":
            rule.update(tier=r.choice(TIERS), pct=-r.randint(1, 9))
        elif k == "OC":
            rule.update(coupon=r.choice(COUPONS), fee=f"{r.randint(5, 60)}.00")
        else:
            rule.update(weight=r.randint(80, 400), pct=r.randint(1, 10))
        chapters.append(rule)
    r.shuffle(chapters[11:])
    numbered = {i + 1: c for i, c in enumerate(chapters)}
    rule_ids = [n for n, c in numbered.items() if c["kind"] in ("LP", "LF", "OR", "OT", "OC", "OW")]
    extra = []
    for n in r.sample(rule_ids, 10):
        extra.append({"kind": "withdraw", "target": n})
    amendable = [n for n in rule_ids if numbered[n]["kind"] in ("LP", "OR", "OW") and
                 n not in {e["target"] for e in extra}]
    for n in r.sample(amendable, 9):
        extra.append({"kind": "amend", "target": n, "pct": r.choice((-1, 1)) * r.randint(1, 15)})
    while len(numbered) + len(extra) < CHAPTERS:
        extra.append({"kind": "note"})
    r.shuffle(extra)
    for e in extra:
        numbered[len(numbered) + 1] = e
    for n, c in numbered.items():
        if c["kind"] in ("LP", "LF", "OR", "OT", "OC", "OW"):
            rules[n] = dict(c)
    for n, c in numbered.items():
        if c["kind"] == "withdraw":
            rules.pop(c["target"], None)
        elif c["kind"] == "amend":
            rules[c["target"]]["pct"] = c["pct"]
    tax = {c["region"]: c["rate"] for c in numbered.values() if c["kind"] == "tax"}
    return {"catalog": catalog, "chapters": numbered, "rules": rules, "tax": tax}


def pct_words(p: int) -> str:
    return f"rises by {p} percent" if p > 0 else f"falls by {-p} percent"


def chapter_text(n: int, c: dict, r: random.Random) -> str:
    k = c["kind"]
    if k == "order":
        title, intro, body = "Order of computation", "This chapter fixes the order in which every provision applies.", (
            "Computation runs in exact decimal arithmetic. For each line, the line amount starts as the unit price "
            "from the catalog times the quantity. Then each provision that acts on lines applies to every matching "
            "line, in the order of the chapter numbers of those provisions. The order amount is then the sum of the "
            "line amounts. Then each provision that acts on the order amount applies, again in chapter number order. "
            "Then the floor of chapter 2 applies, then the regional tax, then the rounding of chapter 3. A provision "
            "that a later chapter amends keeps its own chapter number for ordering. A withdrawn provision does not "
            "apply. A percentage change multiplies the amount it acts on by one plus the percentage over one hundred. "
            "A condition on weight uses the unit weight from the catalog; the total weight of an order is the sum "
            "of unit weight times quantity over its lines.")
    elif k == "floor":
        title, intro, body = "The floor", "This chapter sets a lower limit on the order amount.", (
            "After all provisions on the order amount, the order amount may not be less than one half of the sum of "
            "unit price times quantity over all lines. If it is less, it becomes that half.")
    elif k == "rounding":
        title, intro, body = "Rounding", "This chapter governs rounding.", (
            "Only the final amount, after tax, is rounded: to whole cents, with an exact half going to the even "
            "cent. The result is written with two decimal places.")
    elif k == "tax":
        title, intro = f"Tax in {c['region']}", f"This chapter fixes the tax of the {c['region']} region."
        body = (f"Tax in that region is {c['rate']} percent of the amount after the floor, added to it.")
    elif k == "LP":
        title, intro = "Volume terms", f"This chapter governs goods in the {c['category']} category."
        body = (f"Where a single line carries at least {c['qty']} units of such goods, the amount of that line "
                f"{pct_words(c['pct'])}.")
    elif k == "LF":
        title, intro = "Handling of heavy units", f"This chapter governs goods in the {c['category']} category."
        body = (f"Each unit of such goods whose unit weight is more than {c['weight']} kg adds a handling charge of "
                f"{c['fee']} to the amount of its line.")
    elif k == "OR":
        title, intro = "Regional terms", f"This chapter concerns orders delivered to the {c['region']} region."
        body = f"For such orders the order amount {pct_words(c['pct'])}."
    elif k == "OT":
        title, intro = "Customer terms", f"This chapter sets terms for customers of the {c['tier']} tier."
        body = f"For their orders the order amount {pct_words(c['pct'])}."
    elif k == "OC":
        title, intro = "Coupon", f"This chapter defines the coupon {c['coupon']}."
        body = (f"An order that presents it has {c['fee']} taken from the order amount, but only when the order "
                f"amount at that point is more than twice that figure.")
    elif k == "OW":
        title, intro = "Heavy consignments", "This chapter covers heavy consignments."
        body = (f"When the total weight of an order is more than {c['weight']} kg, "
                f"the order amount {pct_words(c['pct'])}.")
    elif k == "withdraw":
        title, intro = "Withdrawal", "This chapter records a withdrawal."
        body = f"The provision of chapter {c['target']} is withdrawn and no longer applies."
    elif k == "amend":
        title, intro = "Amendment", f"This chapter amends chapter {c['target']}."
        body = (f"The percentage change in chapter {c['target']} is replaced: the amount it acts on now "
                f"{pct_words(c['pct'])}. The rest of that provision is unchanged.")
    else:
        title, intro, body = "Minutes", "This chapter keeps minutes and changes no provision.", ""
    paras = [intro, filler(r, FILL), filler(r, FILL)]
    if r.random() < 0.4:
        paras.append(decoy(r))
    paras += [filler(r, FILL), body, filler(r, FILL), filler(r, FILL)] if body else [filler(r, FILL), filler(r, FILL)]
    return f"# Chapter {n}: {title}\n\n" + "\n\n".join(p for p in paras if p) + "\n"


def write(run: Path) -> None:
    data = build()
    r = random.Random(SEED + 1)
    spec = run / "spec"
    spec.mkdir(parents=True, exist_ok=True)
    for n, c in data["chapters"].items():
        (spec / f"chapter-{n:03d}.md").write_text(chapter_text(n, c, r), encoding="utf-8", newline="\n")
    with (run / "catalog.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["sku", "category", "unit_price", "unit_weight_kg"])
        w.writeheader()
        w.writerows(data["catalog"])
    sample = orders(5, SEED + 2)
    (run / "orders_sample.json").write_text(json.dumps(
        [{"order": o, "total": price(data, o)} for o in sample], indent=1) + "\n", encoding="utf-8")


def orders(n: int, seed: int) -> list[dict]:
    r = random.Random(seed)
    out = []
    for i in range(n):
        lines = [{"sku": f"SKU-{r.randint(1, 60):03d}", "qty": r.choice((1, 1, 2, 3, 5, 8, 12, 16, 20))}
                 for _ in range(r.randint(1, 6))]
        out.append({"id": f"O{seed % 1000}-{i}", "region": r.choice(REGIONS), "tier": r.choice(TIERS),
                    "coupon": r.choice(COUPONS + [None, None, None]), "lines": lines})
    return out


def price(data: dict, order: dict) -> str:
    cat = {c["sku"]: c for c in data["catalog"]}
    rules = sorted(data["rules"].items())
    base, total_w, amount = Decimal(0), Decimal(0), Decimal(0)
    for line in order["lines"]:
        item, qty = cat[line["sku"]], Decimal(line["qty"])
        unit_w = Decimal(item["unit_weight_kg"])
        a = Decimal(item["unit_price"]) * qty
        base += a
        total_w += unit_w * qty
        for _n, rule in rules:
            if rule["kind"] == "LP" and rule["category"] == item["category"] and qty >= rule["qty"]:
                a *= 1 + Decimal(rule["pct"]) / 100
            elif rule["kind"] == "LF" and rule["category"] == item["category"] and unit_w > rule["weight"]:
                a += Decimal(rule["fee"]) * qty
        amount += a
    for _n, rule in rules:
        k = rule["kind"]
        if k == "OR" and order["region"] == rule["region"]:
            amount *= 1 + Decimal(rule["pct"]) / 100
        elif k == "OT" and order["tier"] == rule["tier"]:
            amount *= 1 + Decimal(rule["pct"]) / 100
        elif k == "OC" and order["coupon"] == rule["coupon"] and amount > 2 * Decimal(rule["fee"]):
            amount -= Decimal(rule["fee"])
        elif k == "OW" and total_w > rule["weight"]:
            amount *= 1 + Decimal(rule["pct"]) / 100
    amount = max(amount, base / 2)
    amount *= 1 + Decimal(data["tax"][order["region"]]) / 100
    return str(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))

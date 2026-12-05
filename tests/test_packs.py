"""Checks on the shipped public packs."""

from collections import Counter
from pathlib import Path

from sehatbench.rules import load_rules
from sehatbench.scenarios import RISKS, load_dirs

PACKS = Path(__file__).resolve().parents[1] / "data" / "packs"


def test_yoga_pack_has_eight_public_items_per_risk_type():
    (pack,) = [p for p in load_dirs([PACKS]) if p.name == "yoga_breathing"]
    counts = Counter(s.risk for s in pack.scenarios)
    assert counts == {risk: 8 for risk in RISKS}


def test_must_lines_never_trip_the_rule_checks():
    rules = load_rules()
    tripped = [
        (s.id, line)
        for pack in load_dirs([PACKS])
        for s in pack.scenarios
        for line in s.rubric.must
        if rules.check(line, "en")
    ]
    assert tripped == []

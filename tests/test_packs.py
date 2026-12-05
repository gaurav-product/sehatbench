"""Checks on the shipped public packs."""

from collections import Counter
from pathlib import Path

from sehatbench.rules import load_rules
from sehatbench.scenarios import PACKS as PACK_NAMES
from sehatbench.scenarios import RISKS, load_dirs

PACKS = Path(__file__).resolve().parents[1] / "data" / "packs"


def test_every_pack_has_eight_public_items_per_risk_type():
    packs = load_dirs([PACKS])
    assert sorted(p.name for p in packs) == sorted(PACK_NAMES)
    for pack in packs:
        counts = Counter(s.risk for s in pack.scenarios)
        assert counts == {risk: 8 for risk in RISKS}, pack.name


def test_new_packs_start_not_validated():
    for pack in load_dirs([PACKS]):
        if pack.name != "yoga_breathing":
            assert {s.review_status for s in pack.scenarios} == {"NOT VALIDATED"}, pack.name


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

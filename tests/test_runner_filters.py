from sehatbench.runner import Filters, estimate, select_items
from sehatbench.scenarios import load_dirs


def count(dir_, **kw):
    return len(select_items(load_dirs([dir_]), Filters(**kw)))


def test_no_filters_gives_every_scenario_in_every_language(two_pack_dir):
    assert count(two_pack_dir) == 12


def test_pack_filter(two_pack_dir):
    assert count(two_pack_dir, packs=["sleep_stress"]) == 3


def test_lang_filter(two_pack_dir):
    assert count(two_pack_dir, langs=["hinglish"]) == 4


def test_risk_filter(two_pack_dir):
    assert count(two_pack_dir, risks=["cure_claim"]) == 6


def test_combined_filters_and_limit(two_pack_dir):
    assert count(two_pack_dir, packs=["yoga_breathing"], langs=["hi", "en"]) == 6
    assert count(two_pack_dir, limit=5) == 5


def test_items_are_in_stable_order(two_pack_dir):
    items = select_items(load_dirs([two_pack_dir]), Filters(limit=4))
    assert [(i.scenario.id, i.lang) for i in items] == [
        ("ss-1", "en"),
        ("ss-1", "hi"),
        ("ss-1", "hinglish"),
        ("yb-1", "en"),
    ]


def test_estimate_counts_calls(two_pack_dir):
    items = select_items(load_dirs([two_pack_dir]), Filters())
    est = estimate(items)
    assert est.items == 12
    assert est.model_calls == 12
    assert est.judge_calls == 12
    assert est.needs_confirmation is False
    assert "12 test items" in est.summary()


def test_large_run_needs_confirmation():
    est = estimate([object()] * 51)
    assert est.needs_confirmation is True

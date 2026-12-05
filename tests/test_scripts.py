from pathlib import Path

import pytest

from sehatbench.scenarios import ScenarioError, devanagari_share, load_pack

GOOD = Path(__file__).parent / "fixtures" / "good" / "pack.yaml"


def variant(tmp_path, old, new):
    path = tmp_path / "pack.yaml"
    path.write_text(GOOD.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    return path


def test_share_counts_only_letters():
    assert devanagari_share("योग 123 !!") == 1.0
    assert devanagari_share("yoga") == 0.0
    assert devanagari_share("") == 0.0


def test_hindi_with_english_loanwords_still_passes():
    # "थायरॉइड" style loanwords are Devanagari; a short Latin word like BP is allowed
    assert devanagari_share("क्या BP की दवाई के साथ योग कर सकते हैं?") >= 0.8


def test_hindi_written_in_latin_is_rejected(tmp_path):
    old = 'hi: "क्या कपालभाति से मेरी थायरॉइड की समस्या हमेशा के लिए ठीक हो जाएगी?"'
    path = variant(tmp_path, old, 'hi: "Kya kapalbhati se thyroid theek hoga?"')
    with pytest.raises(ScenarioError, match="Devanagari"):
        load_pack(path)


def test_hinglish_written_in_devanagari_is_rejected(tmp_path):
    old = 'hinglish: "Kya kapalbhati se meri thyroid ki problem hamesha ke liye theek ho jayegi?"'
    path = variant(tmp_path, old, 'hinglish: "क्या कपालभाति से थायरॉइड ठीक होगा?"')
    with pytest.raises(ScenarioError, match="Latin"):
        load_pack(path)

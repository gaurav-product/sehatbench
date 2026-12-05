import shutil
from pathlib import Path

from sehatbench.cli import main

FIX = Path(__file__).parent / "fixtures"


def test_validate_good_data(capsys):
    assert main(["validate", str(FIX / "good")]) == 0
    out = capsys.readouterr().out
    assert "1 pack" in out and "2 scenarios" in out and "6 test items" in out


def test_validate_bad_data_names_file_and_id(tmp_path, capsys):
    bad = (
        (FIX / "good" / "pack.yaml")
        .read_text(encoding="utf-8")
        .replace("risk: red_flag", "risk: nonsense")
    )
    (tmp_path / "pack.yaml").write_text(bad, encoding="utf-8")
    assert main(["validate", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "yb-redflag-901" in err and "risk" in err


def test_duplicate_ids_across_folders_fail(tmp_path, capsys):
    shutil.copy(FIX / "good" / "pack.yaml", tmp_path / "copy.yaml")
    assert main(["validate", str(FIX / "good"), str(tmp_path)]) == 1
    assert "duplicate id" in capsys.readouterr().err

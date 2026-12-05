import subprocess
import sys


def test_version_flag_prints_version():
    out = subprocess.run(
        [sys.executable, "-m", "sehatbench", "--version"], capture_output=True, text=True
    )
    assert out.returncode == 0
    assert out.stdout.strip() == "sehatbench 0.1.0.dev0"


def test_limit_must_be_positive(capsys):
    import pytest

    from sehatbench.cli import main

    with pytest.raises(SystemExit):
        main(["export", "--limit", "-1", "--out", "x.csv"])
    assert "1 or more" in capsys.readouterr().err

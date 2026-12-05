import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_private_paths_are_git_ignored():
    paths = ["data/heldout/x.yaml", "runs/x", ".env"]
    out = subprocess.run(["git", "check-ignore", *paths], cwd=ROOT, capture_output=True, text=True)
    assert sorted(out.stdout.split()) == sorted(paths)


def test_licences_exist():
    assert "MIT License" in (ROOT / "LICENSE").read_text()
    assert "CC BY-SA 4.0" in (ROOT / "data" / "LICENSE").read_text()

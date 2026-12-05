from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_citation_file_is_valid_yaml_with_required_fields():
    data = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    for key in ("cff-version", "message", "title", "authors", "license"):
        assert key in data
    from sehatbench import __version__

    assert str(data["version"]) == __version__


def test_issue_forms_are_valid_yaml():
    for path in (ROOT / ".github" / "ISSUE_TEMPLATE").glob("*.yml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert data["name"] and data["body"], path.name


def test_open_source_files_exist():
    for name in (
        "LICENSE",
        "CHANGELOG.md",
        "CODE_OF_CONDUCT.md",
        "SECURITY.md",
        "CONTRIBUTING.md",
        "docs/DATASHEET.md",
        "data/LICENSE",
    ):
        assert (ROOT / name).exists(), name

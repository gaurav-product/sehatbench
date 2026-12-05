"""Checks on action.yml: structure, and that inputs never get pasted into shell code."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ACTION = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))


def test_action_shape():
    assert ACTION["runs"]["using"] == "composite"
    assert ACTION["inputs"]["model"]["required"] is True
    assert {"pass-rate", "run-dir"} <= set(ACTION["outputs"])


def test_inputs_reach_shell_only_through_env():
    for step in ACTION["runs"]["steps"]:
        script = step.get("run", "")
        assert not re.search(
            r"\$\{\{\s*inputs\.", script.replace('"${{ github.action_path }}"', "")
        ), step.get("name")


def test_keys_are_passed_as_env_not_args():
    step = next(s for s in ACTION["runs"]["steps"] if s.get("id") == "run")
    assert step["env"]["SEHATBENCH_API_KEY"] == "${{ inputs.api-key }}"
    assert "--api-key-env SEHATBENCH_API_KEY" in step["run"]

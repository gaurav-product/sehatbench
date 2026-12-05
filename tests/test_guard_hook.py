"""The Claude Code safety hook blocks or asks for risky commands."""

import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "guard.py"


def decision(tool: str, tool_input: dict) -> str:
    payload = json.dumps({"tool_name": tool, "tool_input": tool_input})
    out = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True)
    if not out.stdout.strip():
        return "allow"
    return json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"]


def test_push_to_main_is_denied():
    assert decision("Bash", {"command": "git push origin main"}) == "deny"


def test_branch_name_containing_main_is_not_denied():
    assert decision("Bash", {"command": "git push origin feat/main-fix"}) == "ask"


def test_force_push_is_denied():
    assert decision("Bash", {"command": "git push --force origin feat/x"}) == "deny"


def test_secret_in_written_file_is_denied():
    key = "sk-ant-" + "a" * 30
    assert decision("Write", {"file_path": "x.py", "content": f"KEY='{key}'"}) == "deny"


def test_plain_test_run_is_allowed():
    assert decision("Bash", {"command": "pytest -q"}) == "allow"

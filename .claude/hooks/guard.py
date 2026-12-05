#!/usr/bin/env python3
"""GAURAV.OS safety guard for Claude Code (PreToolUse hook).

deny = blocked outright; ask = Claude Code asks Gaurav first.
Reads the tool call as JSON on stdin and prints a decision as JSON.
"""
import json
import re
import subprocess
import sys

SECRET_PATTERNS = [
    r"sk-ant-[A-Za-z0-9_\-]{20,}",            # Anthropic
    r"sk-[A-Za-z0-9]{32,}",                    # OpenAI-style
    r"AKIA[0-9A-Z]{16}",                       # AWS access key
    r"gh[pousr]_[A-Za-z0-9]{30,}",             # GitHub tokens
    r"AIza[0-9A-Za-z_\-]{35}",                 # Google API key
    r"xox[baprs]-[A-Za-z0-9\-]{10,}",          # Slack
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",     # private keys
    r"service_role[\"']?\s*[:=]\s*[\"']?eyJ",  # Supabase service-role JWT
]
SECRET_FILES = re.compile(r"(^|/)(\.env(\.[\w-]+)?|.*\.pem|id_rsa|credentials\.json|service[-_]account.*\.json)$")
ENV_OK = re.compile(r"\.env\.(example|sample|template)$")

DENY_BASH = [
    (r"git\s+push\b[^|;&]*\s(--force\b|-f\b|--force-with-lease\b)", "Force-push is blocked."),
    (r"git\s+push\b[^|;&]*\s(\S+:)?(main|master)(\s|$|;|&)", "Pushing to main is blocked. Push a feat/ or fix/ branch and open a PR."),
    (r"git\s+reset\s+--hard\s+origin", "Hard reset to origin is blocked; it discards local work."),
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+(/|~|\$HOME|\.\.?/?\s*$|\*)", "Broad recursive delete is blocked."),
    (r"\bgit\s+clean\s+-[a-zA-Z]*f[a-zA-Z]*d|\bgit\s+clean\s+-[a-zA-Z]*d[a-zA-Z]*f", "git clean -fd is blocked; it deletes untracked files."),
    (r"git\s+add\s+[^|;&]*\.env(\s|$)", "Staging a .env file is blocked."),
    (r"\b(drop\s+(table|database|schema)|truncate\s+table)\b", "Destructive SQL is blocked here. Propose it in the plan for approval."),
]
ASK_BASH = [
    (r"\bgit\s+push\b", "Push to GitHub"),
    (r"\bgh\s+pr\s+(create|merge|close)\b", "Create, merge or close a PR"),
    (r"\bgit\s+merge\b", "Merge branches"),
    (r"\bgit\s+branch\s+-D\b", "Delete a branch"),
    (r"\b(npm|pnpm|yarn)\s+run\s+deploy\b|\bgh-pages\b|\bvercel\b.*--prod|\bnetlify\s+deploy\b.*--prod|\bfirebase\s+deploy\b", "Deploy"),
    (r"\bsupabase\s+(db\s+push|db\s+reset|migration\s+up)\b", "Change the Supabase database"),
    (r"\b(npm|pnpm|yarn)\s+(install|add|i)\s+\S", "Add a dependency"),
    (r"\bpip3?\s+install\b", "Install a Python package"),
    (r"\bgh\s+repo\s+edit\b.*visibility|\bgh\s+secret\s+set\b", "Change repo visibility or secrets"),
]


def decide(kind, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": kind,
        "permissionDecisionReason": f"GAURAV.OS guard: {reason}",
    }}))
    sys.exit(0)


def has_secret(text):
    return any(re.search(p, text or "") for p in SECRET_PATTERNS)


def staged_diff():
    try:
        return subprocess.run(["git", "diff", "--cached", "-U0"], capture_output=True,
                              text=True, timeout=10).stdout
    except Exception:
        return ""


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # never break Claude Code on bad input
    tool = data.get("tool_name", "")
    inp = data.get("tool_input", {}) or {}

    if tool == "Bash":
        cmd = inp.get("command", "")
        for pat, why in DENY_BASH:
            if re.search(pat, cmd, re.I):
                decide("deny", why)
        if re.search(r"\bgit\s+commit\b", cmd) and has_secret(staged_diff()):
            decide("deny", "A staged change looks like a secret key. Move it to an env var and unstage it.")
        for pat, what in ASK_BASH:
            if re.search(pat, cmd, re.I):
                decide("ask", f"{what} needs Gaurav's approval.")
        sys.exit(0)

    if tool in ("Write", "Edit", "MultiEdit"):
        path = inp.get("file_path", "")
        if SECRET_FILES.search(path) and not ENV_OK.search(path):
            decide("ask", f"Writing a secrets file ({path}). Confirm it is gitignored.")
        text = inp.get("content") or inp.get("new_string") or ""
        for e in inp.get("edits", []) or []:
            text += e.get("new_string", "")
        if has_secret(text):
            decide("deny", "This edit contains what looks like a secret key. Use an env var instead.")
    sys.exit(0)


if __name__ == "__main__":
    main()

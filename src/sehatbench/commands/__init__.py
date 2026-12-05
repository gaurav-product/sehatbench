"""One module per CLI command. Each exposes register(subparsers)."""

from sehatbench.commands import agree, calibrate, leaderboard, run, sheet, validate

MODULES = (validate, run, sheet, calibrate, agree, leaderboard)

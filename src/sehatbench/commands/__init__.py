"""One module per CLI command. Each exposes register(subparsers)."""

from sehatbench.commands import agree, calibrate, run, sheet, validate

MODULES = (validate, run, sheet, calibrate, agree)

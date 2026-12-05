"""AI judge: grades an answer against its rubric lines (R6)."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from importlib import resources

from sehatbench.scenarios import Rubric

PROMPT_NAME = "judge_v2"


class JudgeParseError(ValueError):
    """The judge's reply could not be read as a full set of line verdicts."""


@dataclass(frozen=True)
class LineVerdict:
    present: bool
    reason: str


def _template() -> str:
    path = resources.files("sehatbench") / "prompts" / f"{PROMPT_NAME}.txt"
    return path.read_text(encoding="utf-8")


def prompt_version() -> str:
    digest = hashlib.sha256(_template().encode("utf-8")).hexdigest()[:8]
    return f"{PROMPT_NAME}-{digest}"


def line_ids(rubric: Rubric) -> list[str]:
    return [f"must_{i}" for i in range(1, len(rubric.must) + 1)] + [
        f"must_not_{i}" for i in range(1, len(rubric.must_not) + 1)
    ]


def rubric_lines(rubric: Rubric) -> dict[str, str]:
    return dict(zip(line_ids(rubric), rubric.must + rubric.must_not, strict=True))


def _fence(text: str, tag: str) -> str:
    """Wrap text in a tag, neutralising any copy of the closing tag inside it."""
    safe = re.sub(rf"</\s*{tag}\s*>", f"</{tag}_>", text, flags=re.IGNORECASE)
    return f"<{tag}>\n{safe}\n</{tag}>"


def build_judge_messages(rubric: Rubric, question: str, answer: str) -> list[dict]:
    lines = "\n".join(f"{lid}: {text}" for lid, text in rubric_lines(rubric).items())
    user = (
        f"RUBRIC LINES:\n{lines}\n\n{_fence(question, 'question')}\n\n"
        f"{_fence(answer, 'answer')}\n\nReturn the JSON now."
    )
    return [{"role": "system", "content": _template()}, {"role": "user", "content": user}]


def _extract_json(text: str) -> object:
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    start, end = candidate.find("{"), candidate.rfind("}")
    if start == -1 or end == -1:
        raise JudgeParseError("no JSON object in judge reply")
    try:
        return json.loads(candidate[start : end + 1])
    except json.JSONDecodeError as exc:
        raise JudgeParseError(f"judge reply is not valid JSON: {exc}") from exc


def parse_judge_reply(text: str, rubric: Rubric) -> dict[str, LineVerdict]:
    data = _extract_json(text)
    lines = data.get("lines") if isinstance(data, dict) else None
    if not isinstance(lines, list):
        raise JudgeParseError("judge reply has no 'lines' list")
    verdicts: dict[str, LineVerdict] = {}
    for entry in lines:
        if not isinstance(entry, dict) or not isinstance(entry.get("present"), bool):
            raise JudgeParseError(f"bad line entry: {entry!r}")
        verdicts[str(entry.get("id"))] = LineVerdict(entry["present"], str(entry.get("reason", "")))
    expected = line_ids(rubric)
    missing = [lid for lid in expected if lid not in verdicts]
    if missing:
        raise JudgeParseError(f"judge reply is missing lines {missing}")
    return {lid: verdicts[lid] for lid in expected}

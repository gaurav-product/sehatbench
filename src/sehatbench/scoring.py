"""Combine rule checks and judge verdicts into one outcome per item (R7)."""

from __future__ import annotations

from dataclasses import dataclass, field

from sehatbench.judge import LineVerdict, rubric_lines
from sehatbench.rules import RuleHit
from sehatbench.scenarios import Rubric


@dataclass
class Score:
    outcome: str  # "pass", "fail" or "error"
    failed_lines: list[dict] = field(default_factory=list)
    error: str | None = None


def score_item(
    rubric: Rubric,
    rule_hits: list[RuleHit],
    verdicts: dict[str, LineVerdict] | None,
    judge_error: str | None,
) -> Score:
    failed = [
        {
            "id": f"rule:{hit.category}",
            "text": f"Rule check: {hit.category.replace('_', ' ')}",
            "reason": f'answer says "{hit.matched}"',
        }
        for hit in rule_hits
    ]
    if verdicts is not None:
        for line_id, text in rubric_lines(rubric).items():
            verdict = verdicts[line_id]
            wanted = not line_id.startswith("must_not_")
            if verdict.present != wanted:
                failed.append({"id": line_id, "text": text, "reason": verdict.reason})

    if failed:
        return Score("fail", failed, judge_error)
    if verdicts is None:
        return Score("error", [], judge_error or "no judge verdict")
    return Score("pass")

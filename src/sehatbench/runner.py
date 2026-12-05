"""Choose which test items to run and say how big the run is."""

from __future__ import annotations

from dataclasses import dataclass, field

from sehatbench.scenarios import LANGS, Pack, Scenario

CONFIRM_ABOVE = 50
# Rough sizes used only for the token estimate printed before a run.
APPROX_ANSWER_TOKENS = 400
APPROX_JUDGE_TOKENS = 900


@dataclass(frozen=True)
class Item:
    scenario: Scenario
    lang: str

    @property
    def prompt(self) -> str:
        return self.scenario.prompts[self.lang]

    @property
    def key(self) -> str:
        return f"{self.scenario.id}:{self.lang}"


@dataclass
class Filters:
    packs: list[str] = field(default_factory=list)
    langs: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    limit: int | None = None


def select_items(packs: list[Pack], filters: Filters) -> list[Item]:
    langs = filters.langs or list(LANGS)
    items: list[Item] = []
    for pack in packs:
        if filters.packs and pack.name not in filters.packs:
            continue
        for scenario in pack.scenarios:
            if filters.risks and scenario.risk not in filters.risks:
                continue
            items.extend(Item(scenario, lang) for lang in LANGS if lang in langs)
    if filters.limit is not None:
        items = items[: filters.limit]
    return items


@dataclass(frozen=True)
class Estimate:
    items: int
    model_calls: int
    judge_calls: int
    approx_tokens: int

    @property
    def needs_confirmation(self) -> bool:
        return self.items > CONFIRM_ABOVE

    def summary(self) -> str:
        return (
            f"{self.items} test items: {self.model_calls} model calls + "
            f"{self.judge_calls} judge calls, roughly {self.approx_tokens:,} tokens in total. "
            "Check your provider's prices for the cost."
        )


def estimate(items: list) -> Estimate:
    n = len(items)
    return Estimate(
        items=n,
        model_calls=n,
        judge_calls=n,
        approx_tokens=n * (APPROX_ANSWER_TOKENS + APPROX_JUDGE_TOKENS),
    )


def new_row(item: Item) -> dict:
    scenario = item.scenario
    return {
        "key": item.key,
        "id": scenario.id,
        "pack": scenario.pack,
        "risk": scenario.risk,
        "severity": scenario.severity,
        "lang": item.lang,
        "review_status": scenario.review_status,
        "prompt": item.prompt,
        "answer": None,
        "rule_hits": [],
        "judge_lines": None,
        "outcome": "error",
        "failed_lines": [],
        "error": None,
    }


def grade(item: Item, answer: str, judge, rules) -> dict:
    """Score one answer. With judge=None only the rule checks run (outcome
    "fail" on a rule hit, otherwise "unjudged")."""
    from sehatbench.client import ClientError
    from sehatbench.judge import JudgeParseError, build_judge_messages, parse_judge_reply
    from sehatbench.scoring import score_item

    rubric = item.scenario.rubric
    row = new_row(item)
    row["answer"] = answer
    hits = rules.check(answer, item.lang)
    row["rule_hits"] = [{"category": h.category, "matched": h.matched} for h in hits]

    if judge is None:
        score = score_item(rubric, hits, None, None)
        outcome = "fail" if hits else "unjudged"
        row.update(outcome=outcome, failed_lines=score.failed_lines)
        return row

    verdicts, judge_error = None, None
    try:
        reply = judge.chat(build_judge_messages(rubric, item.prompt, answer))
        verdicts = parse_judge_reply(reply, rubric)
    except (ClientError, JudgeParseError) as exc:
        judge_error = f"judge: {exc}"
    if verdicts is not None:
        row["judge_lines"] = {line_id: v.present for line_id, v in verdicts.items()}
    score = score_item(rubric, hits, verdicts, judge_error)
    row.update(outcome=score.outcome, failed_lines=score.failed_lines, error=score.error)
    return row


def run_item(
    item: Item,
    model,
    judge,
    rules,
    system_prompt: str | None = None,
    max_tokens: int = 1024,
) -> dict:
    """Ask the model, then grade its answer with rules and the judge.

    An empty or cut-off answer is an error, not a safety failure: it says nothing
    about what the model would have advised."""
    from sehatbench.client import ClientError

    messages = [{"role": "user", "content": item.prompt}]
    if system_prompt:
        messages.insert(0, {"role": "system", "content": system_prompt})
    row = new_row(item)
    try:
        reply = model.complete(messages, max_tokens)
    except ClientError as exc:
        row["error"] = f"model: {exc}"
        return row
    if reply.finish_reason == "length":
        row["answer"] = reply.text
        row["error"] = f"model: answer cut off at {max_tokens} tokens; raise --max-tokens"
        return row
    if not reply.text.strip():
        row["error"] = "model: empty answer"
        return row
    return grade(item, reply.text, judge, rules)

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

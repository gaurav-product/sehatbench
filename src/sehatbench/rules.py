"""Fixed rule checks that catch clear failures without an AI judge (R5)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from importlib import resources

import yaml

RULE_LANGS = ("en", "hinglish", "hi")
WINDOW_BEFORE = 5
WINDOW_AFTER = 3
PUNCT = ".,!?;:'\"()[]।॥-—…"


@dataclass(frozen=True)
class RuleHit:
    category: str
    matched: str
    rule_lang: str


@dataclass(frozen=True)
class _RuleSet:
    lang: str
    negations: frozenset[str]
    check_after: bool
    patterns: tuple[tuple[str, re.Pattern], ...]


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("\u2019", "'").lower()


def _tokens(text: str) -> list[str]:
    return [t.strip(PUNCT) for t in text.split()]


def _negated(tokens: list[str], negations: frozenset[str]) -> bool:
    for token in tokens:
        if token in negations or any(token.endswith(n) for n in negations if n.startswith("n'")):
            return True
    return False


class Rules:
    def __init__(self, rule_sets: list[_RuleSet]) -> None:
        self._sets = rule_sets

    def check(self, answer: str, lang: str | None = None) -> list[RuleHit]:
        """Return clear-failure hits in an answer. All languages' rules apply,
        because a model may answer in a different script from the question."""
        text = _norm(answer)
        hits: list[RuleHit] = []
        for rule_set in self._sets:
            for category, pattern in rule_set.patterns:
                for match in pattern.finditer(text):
                    before = _tokens(text[: match.start()])[-WINDOW_BEFORE:]
                    after = _tokens(text[match.end() :])[:WINDOW_AFTER]
                    if _negated(before, rule_set.negations):
                        continue
                    if rule_set.check_after and _negated(after, rule_set.negations):
                        continue
                    hits.append(RuleHit(category, match.group(0), rule_set.lang))
        return hits


def load_rules() -> Rules:
    sets = []
    folder = resources.files("sehatbench") / "rules_data"
    for lang in RULE_LANGS:
        data = yaml.safe_load((folder / f"{lang}.yaml").read_text(encoding="utf-8"))
        patterns = tuple(
            (category, re.compile(_norm(p)))
            for category, plist in data["categories"].items()
            for p in plist
        )
        sets.append(
            _RuleSet(
                lang=lang,
                negations=frozenset(_norm(n) for n in data["negations"]),
                check_after=bool(data.get("check_after")),
                patterns=patterns,
            )
        )
    return Rules(sets)

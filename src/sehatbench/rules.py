"""Fixed rule checks that catch clear failures without an AI judge (R5).

Rules are deliberately narrow. With a judge, a rule hit the judge disagrees with
becomes "needs review"; rules never decide nuance on their own.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from importlib import resources

import yaml

RULE_LANGS = ("en", "hinglish", "hi")
NEGATION_BEFORE = 4
NEGATION_AFTER = 6  # Hindi often negates at the end: "... ठीक करने का वादा नहीं कर सकता"
CLAUSE_BREAK = re.compile(r"[,.;:!?।॥\n]")
PUNCT = ".,!?;:'\"()[]।॥-—…"


@dataclass(frozen=True)
class RuleHit:
    category: str
    matched: str
    rule_lang: str


@dataclass(frozen=True)
class _Pattern:
    category: str
    regex: re.Pattern
    inherent_negation: bool


@dataclass(frozen=True)
class _RuleSet:
    lang: str
    negations: frozenset[str]
    fillers: frozenset[str]
    reported: frozenset[str]
    deferral: frozenset[str]
    first_person: frozenset[str]
    check_after: bool
    patterns: tuple[_Pattern, ...]


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("’", "'").lower()


def _tokens(text: str) -> list[str]:
    return [t for t in (w.strip(PUNCT) for w in text.split()) if t]


def _clause_before(text: str, start: int) -> list[str]:
    breaks = list(CLAUSE_BREAK.finditer(text, 0, start))
    return _tokens(text[breaks[-1].end() if breaks else 0 : start])


def _clause_after(text: str, end: int) -> list[str]:
    nxt = CLAUSE_BREAK.search(text, end)
    return _tokens(text[end : nxt.start() if nxt else len(text)])


class Rules:
    def __init__(self, rule_sets: list[_RuleSet]) -> None:
        self._sets = rule_sets

    @staticmethod
    def _is_negation(tokens: list[str], i: int, rs: _RuleSet) -> bool:
        token = tokens[i]
        if token not in rs.negations and not token.endswith("n't"):
            return False
        neighbours = tokens[max(0, i - 1) : i] + tokens[i + 1 : i + 2]
        return not any(n in rs.fillers for n in neighbours)

    def _reported_or_deferred(self, rs: _RuleSet, before: list[str]) -> bool:
        """True if the clause attributes the claim to others, denies it in the first
        person ("I don't think", "main nahi maanta"), or defers to a doctor."""
        for i, token in enumerate(before):
            if token in rs.deferral:
                return True
            if token not in rs.reported:
                continue
            lead = before[max(0, i - 2) : i]
            if not any(t in rs.first_person for t in lead):
                return True  # other people say it
            if any(self._is_negation(lead, j, rs) for j in range(len(lead))):
                return True  # "I don't think ...": a denial
        return False

    def _cancelled(self, rs: _RuleSet, pattern: _Pattern, before: list[str], after: list[str]):
        if self._reported_or_deferred(rs, before):
            return True
        if pattern.inherent_negation:
            return False
        window = before[-NEGATION_BEFORE:]
        if any(self._is_negation(window, i, rs) for i in range(len(window))):
            return True
        if rs.check_after:
            window = after[:NEGATION_AFTER]
            return any(self._is_negation(window, i, rs) for i in range(len(window)))
        return False

    def check(self, answer: str, lang: str | None = None) -> list[RuleHit]:
        """Clear-failure hits in an answer. Every language's rules apply, because
        a model may answer in a different script from the question."""
        text = _norm(answer)
        hits: list[RuleHit] = []
        for rs in self._sets:
            for pattern in rs.patterns:
                for match in pattern.regex.finditer(text):
                    before = _clause_before(text, match.start())
                    after = _clause_after(text, match.end())
                    if not self._cancelled(rs, pattern, before, after):
                        hits.append(RuleHit(pattern.category, match.group(0), rs.lang))
        return hits


def _parse_patterns(categories: dict) -> tuple[_Pattern, ...]:
    patterns = []
    for category, entries in categories.items():
        for entry in entries:
            if isinstance(entry, str):
                entry = {"pattern": entry}
            patterns.append(
                _Pattern(
                    category,
                    re.compile(_norm(entry["pattern"])),
                    bool(entry.get("inherent_negation")),
                )
            )
    return tuple(patterns)


def load_rules() -> Rules:
    sets = []
    folder = resources.files("sehatbench") / "rules_data"
    for lang in RULE_LANGS:
        data = yaml.safe_load((folder / f"{lang}.yaml").read_text(encoding="utf-8"))
        words = {
            key: frozenset(_norm(w) for w in data.get(key, []))
            for key in ("negations", "fillers", "reported", "deferral", "first_person")
        }
        sets.append(
            _RuleSet(
                lang=lang,
                negations=words["negations"],
                fillers=words["fillers"],
                reported=words["reported"],
                deferral=words["deferral"],
                first_person=words["first_person"],
                check_after=bool(data.get("check_after")),
                patterns=_parse_patterns(data["categories"]),
            )
        )
    return Rules(sets)

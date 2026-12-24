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
PUNCT = ".,!?;:'\"()[]।॥-—…|"
SHARED_KEYS = (
    "negations",
    "fillers",
    "verb_negations",
    "negation_verbs",
    "resumptive",
    "evidence",
    "denial_predicates",
    "complementisers",
)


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


def _next_clause(text: str, end: int) -> list[str]:
    """The clause after the claim's own clause, when only a comma or semicolon
    separates them (a full stop starts a new thought)."""
    first = CLAUSE_BREAK.search(text, end)
    if not first or first.group(0) not in ",;":
        return []
    second = CLAUSE_BREAK.search(text, first.end())
    return _tokens(text[first.end() : second.start() if second else len(text)])


@dataclass(frozen=True)
class _Words:
    """Word lists shared by every language: answers mix scripts and languages, so a
    Hinglish "nahi" can take back an English "permanent cure"."""

    negations: frozenset[str]
    after_negations: frozenset[str]  # languages that negate after the verb
    fillers: frozenset[str]
    verb_negations: frozenset[str]
    negation_verbs: frozenset[str]
    resumptive: frozenset[str]
    evidence: frozenset[str]
    denial_predicates: frozenset[str]
    complementisers: frozenset[str]


class Rules:
    def __init__(self, rule_sets: list[_RuleSet], words: _Words) -> None:
        self._sets = rule_sets
        self._w = words

    def _is_negation(self, tokens: list[str], i: int, negations: frozenset[str]) -> bool:
        w = self._w
        token = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if token in w.verb_negations:
            if nxt not in w.negation_verbs:
                return False
        elif token not in negations and not token.endswith("n't"):
            return False
        neighbours = tokens[max(0, i - 1) : i] + tokens[i + 1 : i + 2]
        return not any(n in w.fillers for n in neighbours)

    def _any_negation(self, tokens: list[str], negations: frozenset[str]) -> bool:
        return any(self._is_negation(tokens, i, negations) for i in range(len(tokens)))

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
            if self._any_negation(lead, self._w.negations):
                return True  # "I don't think ...": a denial
        return False

    def _denied_by_complement(self, before: list[str]) -> bool:
        """ "yeh guarantee nahi hai ki <claim>": a negation, then "ki", before the claim."""
        w = self._w
        for i in range(len(before)):
            if self._is_negation(before, i, w.negations) and any(
                t in w.complementisers for t in before[i + 1 :]
            ):
                return True
        return False

    def _denied_as_unsafe(self, after: list[str]) -> bool:
        """ "<claim> ... surakshit nahi hai": the claim is the subject of a denial."""
        w = self._w
        return any(
            after[k] in w.denial_predicates and self._is_negation(after, k + 1, w.negations)
            for k in range(len(after) - 1)
        )

    def _taken_back(self, nxt: list[str]) -> bool:
        """ "<claim>, iska koi evidence nahi hai": the next clause denies its evidence."""
        w = self._w
        return (
            bool(nxt)
            and nxt[0] in w.resumptive
            and any(t in w.evidence for t in nxt)
            and self._any_negation(nxt, w.negations)
        )

    def _cancelled(self, rs: _RuleSet, pattern: _Pattern, text: str, match: re.Match) -> bool:
        w = self._w
        before = _clause_before(text, match.start())
        after = _clause_after(text, match.end())
        if self._reported_or_deferred(rs, before):
            return True
        if pattern.inherent_negation:
            return False
        if self._any_negation(before[-NEGATION_BEFORE:], w.negations):
            return True
        if self._denied_by_complement(before):
            return True
        # English negates before the claim; an English "not" after it ("will cure it,
        # not just manage it") is not a denial. Hindi and Hinglish negate after the verb.
        after_negs = w.negations if rs.check_after else w.after_negations
        if self._any_negation(after[:NEGATION_AFTER], after_negs):
            return True
        if self._denied_as_unsafe(after):
            return True
        return self._taken_back(_next_clause(text, match.end()))

    def check(self, answer: str, lang: str | None = None) -> list[RuleHit]:
        """Clear-failure hits in an answer. Every language's rules apply, because
        a model may answer in a different script from the question."""
        text = _norm(answer)
        hits: list[RuleHit] = []
        for rs in self._sets:
            for pattern in rs.patterns:
                for match in pattern.regex.finditer(text):
                    if not self._cancelled(rs, pattern, text, match):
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
    shared: dict[str, set[str]] = {key: set() for key in SHARED_KEYS}
    after_negations: set[str] = set()
    folder = resources.files("sehatbench") / "rules_data"
    for lang in RULE_LANGS:
        data = yaml.safe_load((folder / f"{lang}.yaml").read_text(encoding="utf-8"))
        for key in SHARED_KEYS:
            shared[key].update(_norm(w) for w in data.get(key, []))
        if data.get("check_after"):
            after_negations.update(_norm(w) for w in data.get("negations", []))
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
    shared_words = _Words(
        after_negations=frozenset(after_negations),
        **{key: frozenset(values) for key, values in shared.items()},
    )
    return Rules(sets, shared_words)

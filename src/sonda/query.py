"""Query parsing: words, "phrases", prefix*, -negation, site:/lang: filters."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .textproc import fold, stem

_TOKEN = re.compile(r'(-?)(?:"([^"]*)"|(\S+))')
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass
class Term:
    keys: list[str]
    kind: str = "word"  # word | phrase | prefix
    negated: bool = False
    or_prev: bool = False


@dataclass
class ParsedQuery:
    terms: list[Term] = field(default_factory=list)
    site: str | None = None
    lang: str | None = None

    @property
    def positive(self) -> list[Term]:
        return [t for t in self.terms if not t.negated]

    def match_expression(self) -> str | None:
        """FTS5 MATCH expression, or None if there is nothing to search for."""
        pos = self.positive
        neg = [t for t in self.terms if t.negated]
        if not pos:
            return None
        groups: list[list[str]] = []
        current: list[str] = [_fts(pos[0])]
        for t in pos[1:]:
            if t.or_prev:
                current.append(_fts(t))
            else:
                groups.append(current)
                current = [_fts(t)]
        groups.append(current)
        parts = [f"({' OR '.join(g)})" if len(g) > 1 else g[0] for g in groups]
        expr = " ".join(parts)
        if neg:
            expr = f"({expr}) NOT ({' OR '.join(_fts(t) for t in neg)})"
        return expr


def _fts(term: Term) -> str:
    if term.kind == "prefix":
        return f'"{term.keys[0]}" *'
    return '"' + " ".join(term.keys) + '"'


def parse_query(raw: str) -> ParsedQuery:
    """Parse a user query. Never raises; punctuation-only input gives no terms."""
    q = ParsedQuery()
    pending_or = False
    for m in _TOKEN.finditer(raw):
        neg, phrase, word = bool(m.group(1)), m.group(2), m.group(3)
        if phrase is not None:
            keys = [stem(w) for w in _WORD.findall(phrase)]
            if keys:
                or_prev = pending_or and not neg and any(not t.negated for t in q.terms)
                q.terms.append(Term(keys, "phrase" if len(keys) > 1 else "word", neg, or_prev))
            pending_or = False
            continue
        assert word is not None
        if word == "OR":
            pending_or = not pending_or
            continue
        low = word.lower()
        if low.startswith("site:") and len(low) > 5:
            q.site = low[5:]
            pending_or = False
        elif low.startswith("lang:") and len(low) > 5:
            q.lang = low[5:]
            pending_or = False
        elif word.endswith("*") and _WORD.findall(word):
            prefix = fold("".join(_WORD.findall(word)))
            if prefix:
                or_prev = pending_or and not neg and any(not t.negated for t in q.terms)
                q.terms.append(Term([prefix], "prefix", neg, or_prev))
            pending_or = False
        else:
            for w in _WORD.findall(word):
                or_prev = pending_or and not neg and any(not t.negated for t in q.terms)
                q.terms.append(Term([stem(w)], "word", neg, or_prev))
            pending_or = False
    return q

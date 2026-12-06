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
        pos = [_fts(t) for t in self.positive]
        neg = [_fts(t) for t in self.terms if t.negated]
        if not pos:
            return None
        expr = " ".join(pos)
        if neg:
            expr = f"({expr}) NOT ({' OR '.join(neg)})"
        return expr


def _fts(term: Term) -> str:
    if term.kind == "prefix":
        return f'"{term.keys[0]}" *'
    return '"' + " ".join(term.keys) + '"'


def parse_query(raw: str) -> ParsedQuery:
    """Parse a user query. Never raises; punctuation-only input gives no terms."""
    q = ParsedQuery()
    for m in _TOKEN.finditer(raw):
        neg, phrase, word = bool(m.group(1)), m.group(2), m.group(3)
        if phrase is not None:
            keys = [stem(w) for w in _WORD.findall(phrase)]
            if keys:
                q.terms.append(Term(keys, "phrase" if len(keys) > 1 else "word", neg))
            continue
        assert word is not None
        low = word.lower()
        if low.startswith("site:") and len(low) > 5:
            q.site = low[5:]
        elif low.startswith("lang:") and len(low) > 5:
            q.lang = low[5:]
        elif word.endswith("*") and _WORD.findall(word):
            prefix = fold("".join(_WORD.findall(word)))
            if prefix:
                q.terms.append(Term([prefix], "prefix", neg))
        else:
            for w in _WORD.findall(word):
                q.terms.append(Term([stem(w)], "word", neg))
    return q

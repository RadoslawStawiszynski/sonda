"""Full-text search: FTS5 + BM25 ranking, filters, snippets, optional semantic re-rank."""

from __future__ import annotations

import html
import sqlite3
from dataclasses import dataclass, field

from . import embed
from .query import ParsedQuery, parse_query
from .textproc import stem, tokenize

TITLE_WEIGHT = 5.0  # bm25 column weights: a title hit counts 5x a body hit
BODY_WEIGHT = 1.0
SNIPPET_CHARS = 240
SEMANTIC_WEIGHT = 0.5
CANDIDATES = 50


@dataclass
class Hit:
    page_id: int
    url: str
    title: str
    domain: str
    lang: str
    published: str | None
    fetched_at: str
    score: float  # higher is better
    snippet: str  # HTML-safe, matched terms in <mark>
    bm25: float = 0.0
    semantic: float | None = None


@dataclass
class SearchResult:
    query: str
    total: int
    hits: list[Hit] = field(default_factory=list)
    semantic_used: bool = False
    warning: str | None = None


def _matcher(parsed: ParsedQuery):  # type: ignore[no-untyped-def]
    exact = {k for t in parsed.positive if t.kind != "prefix" for k in t.keys}
    prefixes = [t.keys[0] for t in parsed.positive if t.kind == "prefix"]

    def is_match(raw: str) -> bool:
        key = stem(raw)
        if key in exact:
            return True
        return any(key.startswith(p) for p in prefixes)

    return is_match


def make_snippet(text: str, parsed: ParsedQuery, width: int = SNIPPET_CHARS) -> str:
    """Pick the densest window of query matches and wrap matched words in <mark>.

    Matching happens on stems, so "wyszukiwarce" is highlighted for the query "wyszukiwarka".
    The result is HTML-escaped; only <mark> tags are added.
    """
    is_match = _matcher(parsed)
    tokens = tokenize(text)
    hits = [(s, e) for s, e, raw in tokens if is_match(raw)]
    if not hits:
        cut = text[:width].rstrip()
        return html.escape(cut) + ("…" if len(text) > width else "")
    # Window start candidates: each hit; score = number of hits within `width` chars.
    best_i, best_n = 0, -1
    for i, (s, _) in enumerate(hits):
        n = sum(1 for s2, e2 in hits[i:] if e2 - s <= width)
        if n > best_n:
            best_i, best_n = i, n
    start = max(0, hits[best_i][0] - width // 6)
    if start > 0:  # snap to a word boundary
        sp = text.find(" ", start)
        start = sp + 1 if 0 <= sp < hits[best_i][0] else start
    end = min(len(text), start + width)
    if end < len(text):
        sp = text.rfind(" ", start, end)
        end = sp if sp > hits[best_i][1] else end
    parts: list[str] = []
    pos = start
    for s, e in hits:
        if s < start or e > end:
            continue
        parts.append(html.escape(text[pos:s]))
        parts.append(f"<mark>{html.escape(text[s:e])}</mark>")
        pos = e
    parts.append(html.escape(text[pos:end]))
    body = "".join(parts).replace("\n", " ")
    return ("…" if start > 0 else "") + body.strip() + ("…" if end < len(text) else "")


def search(
    conn: sqlite3.Connection,
    raw_query: str,
    *,
    limit: int = 10,
    offset: int = 0,
    domain: str | None = None,
    lang: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    semantic: bool = False,
) -> SearchResult:
    """Search the index. Dates are ISO (YYYY-MM-DD) and compare against the page's
    published date, falling back to the fetch date."""
    parsed = parse_query(raw_query)
    result = SearchResult(query=raw_query, total=0)
    expr = parsed.match_expression()
    if expr is None:
        return result
    domain = domain or parsed.site
    lang = lang or parsed.lang

    where = ["pages_fts MATCH ?"]
    params: list[object] = [expr]
    if domain:
        where.append("(p.domain = ? OR p.domain LIKE ?)")
        params += [domain.lower(), f"%.{domain.lower()}"]
    if lang:
        where.append("p.lang = ?")
        params.append(lang.lower())
    if date_from:
        where.append("substr(COALESCE(p.published, p.fetched_at), 1, 10) >= ?")
        params.append(date_from)
    if date_to:
        where.append("substr(COALESCE(p.published, p.fetched_at), 1, 10) <= ?")
        params.append(date_to)
    cond = " AND ".join(where)
    base = "FROM pages_fts JOIN pages p ON p.id = pages_fts.rowid WHERE " + cond

    try:
        result.total = conn.execute(f"SELECT count(*) {base}", params).fetchone()[0]
        use_sem = semantic
        fetch_n = max(limit + offset, CANDIDATES) if use_sem else limit
        rows = conn.execute(
            f"SELECT p.*, bm25(pages_fts, {TITLE_WEIGHT}, {BODY_WEIGHT}) AS rank {base} "
            "ORDER BY rank LIMIT ? OFFSET ?",
            [*params, fetch_n, 0 if use_sem else offset],
        ).fetchall()
    except sqlite3.OperationalError as exc:  # malformed FTS expression etc.
        result.warning = str(exc)
        return result

    hits = [
        Hit(
            page_id=r["id"], url=r["url"], title=r["title"] or r["url"], domain=r["domain"],
            lang=r["lang"], published=r["published"], fetched_at=r["fetched_at"],
            score=-r["rank"], bm25=-r["rank"], snippet=make_snippet(r["text"], parsed),
        )
        for r in rows
    ]  # fmt: skip

    if semantic:
        hits = _rerank(conn, hits, raw_query, result)
        hits = hits[offset : offset + limit]
    result.hits = hits
    return result


def _rerank(conn: sqlite3.Connection, hits: list[Hit], query: str, result: SearchResult) -> list[Hit]:
    """Blend normalized BM25 with cosine similarity of Ollama embeddings.

    Falls back silently (with a warning) to BM25 order if Ollama is unreachable or the
    pages have no vectors.
    """
    if not hits:
        return hits
    try:
        qvec = embed.embed_texts([query], timeout=20.0)[0]
    except Exception as exc:  # network, model missing, ...
        result.warning = f"semantic re-ranking unavailable: {type(exc).__name__}"
        return hits
    marks = ",".join("?" * len(hits))
    vecs = {
        r["page_id"]: embed.unpack(r["vec"])
        for r in conn.execute(
            f"SELECT page_id, vec FROM embeddings WHERE page_id IN ({marks})",
            [h.page_id for h in hits],
        )
    }
    if not vecs:
        result.warning = "no embeddings stored; run `sonda embed`"
        return hits
    lo = min(h.bm25 for h in hits)
    hi = max(h.bm25 for h in hits)
    for h in hits:
        norm = (h.bm25 - lo) / (hi - lo) if hi > lo else 1.0
        v = vecs.get(h.page_id)
        if v is None:
            h.score = norm * (1 - SEMANTIC_WEIGHT)
            continue
        h.semantic = embed.cosine(qvec, v)
        h.score = (1 - SEMANTIC_WEIGHT) * norm + SEMANTIC_WEIGHT * max(0.0, h.semantic)
    result.semantic_used = True
    return sorted(hits, key=lambda h: -h.score)

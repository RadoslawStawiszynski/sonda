"""Index statistics and per-site word counts (a nod to the original "word finder")."""

from __future__ import annotations

import sqlite3
from typing import Any

from .textproc import top_words


def overview(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(
        "SELECT count(*) AS pages, count(DISTINCT domain) AS domains, "
        "COALESCE(sum(word_count),0) AS words FROM pages"
    ).fetchone()
    langs = conn.execute(
        "SELECT COALESCE(NULLIF(lang,''),'?') AS lang, count(*) AS n FROM pages GROUP BY 1 ORDER BY n DESC"
    ).fetchall()
    embedded = conn.execute("SELECT count(*) FROM embeddings").fetchone()[0]
    return {
        "pages": row["pages"],
        "domains": row["domains"],
        "words": row["words"],
        "languages": {r["lang"]: r["n"] for r in langs},
        "embedded": embedded,
    }


def domains(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT domain, count(*) AS pages, sum(word_count) AS words FROM pages "
        "GROUP BY domain ORDER BY pages DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def site_top_words(
    conn: sqlite3.Connection, domain: str | None = None, lang: str | None = None, limit: int = 20
) -> list[tuple[str, int]]:
    """Most frequent content words (stopwords removed, inflected forms merged)."""
    sql = "SELECT text FROM pages WHERE 1=1"
    params: list[str] = []
    if domain:
        sql += " AND domain = ?"
        params.append(domain)
    if lang:
        sql += " AND lang = ?"
        params.append(lang)
    return top_words([r["text"] for r in conn.execute(sql, params)], limit)


def crawls(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM crawls ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def crawl_detail(conn: sqlite3.Connection, crawl_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM crawls WHERE id=?", (crawl_id,)).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["pending"] = conn.execute(
        "SELECT count(*) FROM frontier WHERE crawl_id=? AND status='pending'", (crawl_id,)
    ).fetchone()[0]
    data["problems"] = [
        dict(r)
        for r in conn.execute(
            "SELECT url, status, detail FROM frontier WHERE crawl_id=? "
            "AND status IN ('error','robots') ORDER BY rowid DESC LIMIT 12",
            (crawl_id,),
        )
    ]
    return data

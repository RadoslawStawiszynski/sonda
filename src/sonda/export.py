"""Index export: iterate over stored pages."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

_KEYS = ("url", "title", "domain", "lang", "published", "fetched_at", "text")


def iter_pages(conn: sqlite3.Connection, domain: str | None = None) -> Iterator[dict[str, str | None]]:
    """Yield pages ordered by id as dicts with keys url, title, domain, lang, published, fetched_at, text.

    If *domain* is given, only pages whose domain equals it or is a subdomain are returned.
    """
    sql = "SELECT url, title, domain, lang, published, fetched_at, text FROM pages"
    params: list[str] = []
    if domain is not None:
        sql += " WHERE domain = ? OR domain LIKE ?"
        params.extend([domain, f"%.{domain}"])
    sql += " ORDER BY id"
    for row in conn.execute(sql, params):
        yield dict(zip(_KEYS, row, strict=True))

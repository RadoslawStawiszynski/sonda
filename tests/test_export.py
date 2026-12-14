from __future__ import annotations

import sqlite3

from sonda.export import iter_pages


def test_iter_pages_all(conn: sqlite3.Connection) -> None:
    expected = conn.execute("SELECT count(*) FROM pages").fetchone()[0]
    pages = list(iter_pages(conn))
    assert len(pages) == expected
    assert expected > 0
    for p in pages:
        assert set(p.keys()) == {"url", "title", "domain", "lang", "published", "fetched_at", "text"}


def test_iter_pages_domain_filter(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT domain FROM pages LIMIT 1").fetchone()
    assert row is not None
    domain = row["domain"]
    pages = list(iter_pages(conn, domain=domain))
    assert len(pages) > 0
    for p in pages:
        assert p["domain"] == domain or p["domain"].endswith(f".{domain}")

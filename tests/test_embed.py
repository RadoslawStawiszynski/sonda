from __future__ import annotations

import sqlite3

import pytest

from sonda import embed
from sonda.search import search


def test_pack_roundtrip_and_cosine() -> None:
    v = [0.5, -1.0, 2.0]
    assert embed.unpack(embed.pack(v)) == v
    assert embed.cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert embed.cosine([1, 0], [0, 1]) == pytest.approx(0.0)
    assert embed.cosine([0, 0], [1, 1]) == 0.0


def test_semantic_rerank_reorders_with_stubbed_embeddings(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = search(conn, "wyszukiwarka", limit=10)
    assert len(base.hits) >= 3
    target = base.hits[1]  # runner-up by BM25: give it a perfect semantic match
    rows = conn.execute("SELECT id FROM pages").fetchall()
    for r in rows:
        vec = [1.0, 0.0] if r["id"] == target.page_id else [0.0, 1.0]
        conn.execute("INSERT OR REPLACE INTO embeddings VALUES (?,?,?)", (r["id"], "stub", embed.pack(vec)))
    monkeypatch.setattr(embed, "embed_texts", lambda texts, **kw: [[1.0, 0.0] for _ in texts])
    res = search(conn, "wyszukiwarka", limit=10, semantic=True)
    assert res.semantic_used and res.hits[0].page_id == target.page_id
    conn.execute("DELETE FROM embeddings")


def test_semantic_falls_back_when_ollama_down(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*a: object, **k: object) -> None:
        raise ConnectionError("down")

    monkeypatch.setattr(embed, "embed_texts", boom)
    plain = search(conn, "wyszukiwarka", limit=5)
    res = search(conn, "wyszukiwarka", limit=5, semantic=True)
    assert not res.semantic_used and res.warning and "unavailable" in res.warning
    assert [h.url for h in res.hits] == [h.url for h in plain.hits]


@pytest.mark.skipif(not embed.available(), reason="Ollama / qwen3-embedding:0.6b not reachable")
def test_live_ollama_embedding_and_rerank(conn: sqlite3.Connection) -> None:
    n = embed.embed_missing(conn)
    assert n >= 0
    res = search(conn, "wyszukiwarka", limit=5, semantic=True)
    assert res.semantic_used
    assert all(h.semantic is not None for h in res.hits)
    conn.execute("DELETE FROM embeddings")

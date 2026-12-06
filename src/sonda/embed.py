"""Optional semantic re-ranking with local embeddings (Ollama). Everything here may be absent."""

from __future__ import annotations

import math
import os
import sqlite3
import struct

import httpx

OLLAMA_URL = os.environ.get("SONDA_OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("SONDA_EMBED_MODEL", "qwen3-embedding:0.6b")
MAX_CHARS = 2000


def pack(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def unpack(blob: bytes) -> list[float]:
    return list(struct.unpack(f"{len(blob) // 4}f", blob))


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def available(url: str = OLLAMA_URL, model: str = MODEL, timeout: float = 1.5) -> bool:
    """True if Ollama answers and has the embedding model pulled."""
    try:
        r = httpx.get(f"{url}/api/tags", timeout=timeout)
        r.raise_for_status()
        names = {m.get("name", "") for m in r.json().get("models", [])}
    except (httpx.HTTPError, ValueError):
        return False
    return model in names or f"{model}:latest" in names


def embed_texts(
    texts: list[str], url: str = OLLAMA_URL, model: str = MODEL, timeout: float = 120.0
) -> list[list[float]]:
    r = httpx.post(
        f"{url}/api/embed",
        json={"model": model, "input": [t[:MAX_CHARS] for t in texts]},
        timeout=timeout,
    )
    r.raise_for_status()
    data = r.json()["embeddings"]
    return [list(map(float, v)) for v in data]


def embed_missing(conn: sqlite3.Connection, batch: int = 16) -> int:
    """Embed pages that have no vector yet. Returns the number embedded."""
    rows = conn.execute(
        "SELECT id, title, text FROM pages WHERE id NOT IN (SELECT page_id FROM embeddings)"
    ).fetchall()
    done = 0
    for i in range(0, len(rows), batch):
        chunk = rows[i : i + batch]
        vecs = embed_texts([f"{r['title']}\n{r['text']}" for r in chunk])
        with conn:
            conn.executemany(
                "INSERT OR REPLACE INTO embeddings(page_id, model, vec) VALUES (?,?,?)",
                [(r["id"], MODEL, pack(v)) for r, v in zip(chunk, vecs, strict=True)],
            )
        done += len(chunk)
    return done

"""SQLite storage: crawl state (resumable frontier), pages, FTS5 index, embeddings."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS crawls (
    id INTEGER PRIMARY KEY,
    seeds TEXT NOT NULL,
    config TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',  -- running | done | stopped | interrupted
    started_at TEXT NOT NULL,
    finished_at TEXT,
    fetched INTEGER NOT NULL DEFAULT 0,
    indexed INTEGER NOT NULL DEFAULT 0,
    duplicates INTEGER NOT NULL DEFAULT 0,
    robots_blocked INTEGER NOT NULL DEFAULT 0,
    filtered INTEGER NOT NULL DEFAULT 0,
    errors INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS frontier (
    crawl_id INTEGER NOT NULL REFERENCES crawls(id),
    url TEXT NOT NULL,
    depth INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
      -- pending | done | duplicate | robots | filtered | noindex | error | skipped
    detail TEXT,
    PRIMARY KEY (crawl_id, url)
);
CREATE INDEX IF NOT EXISTS frontier_status ON frontier(crawl_id, status);
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL DEFAULT '',
    published TEXT,          -- ISO date from page metadata, if any
    fetched_at TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    text TEXT NOT NULL,
    word_count INTEGER NOT NULL DEFAULT 0,
    crawl_id INTEGER
);
CREATE INDEX IF NOT EXISTS pages_domain ON pages(domain);
CREATE INDEX IF NOT EXISTS pages_hash ON pages(content_hash);
CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
    title, body, tokenize = 'unicode61 remove_diacritics 0', prefix = '2 3 4'
);
CREATE TABLE IF NOT EXISTS embeddings (
    page_id INTEGER PRIMARY KEY REFERENCES pages(id) ON DELETE CASCADE,
    model TEXT NOT NULL,
    vec BLOB NOT NULL
);
"""


def default_path() -> str:
    return os.environ.get("SONDA_DB", "sonda.db")


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """Open (and initialize) the database. Safe to call from several threads' own conns."""
    conn = sqlite3.connect(str(path or default_path()), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    return conn

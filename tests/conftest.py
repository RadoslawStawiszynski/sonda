from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from fixture_site.server import FixtureServer
from sonda.crawler import CrawlConfig, Crawler
from sonda.db import connect


@pytest.fixture(scope="session")
def site() -> Iterator[FixtureServer]:
    srv = FixtureServer().start()
    yield srv
    srv.stop()


def run_crawl(site: FixtureServer, db: Path, **kw: object) -> tuple[int, sqlite3.Connection]:
    cfg = CrawlConfig(seeds=[site.base + "/"], max_pages=200, max_depth=3, delay=0.0, **kw)  # type: ignore[arg-type]
    conn = connect(db)
    cid = asyncio.run(Crawler(cfg, conn=conn).run())
    return cid, conn


@pytest.fixture(scope="session")
def crawled(site: FixtureServer, tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, int]]:
    """A full crawl of the fixture site, shared by read-only tests."""
    db = tmp_path_factory.mktemp("idx") / "sonda.db"
    cid, conn = run_crawl(site, db)
    conn.close()
    yield db, cid


@pytest.fixture()
def conn(crawled: tuple[Path, int]) -> Iterator[sqlite3.Connection]:
    c = connect(crawled[0])
    yield c
    c.close()

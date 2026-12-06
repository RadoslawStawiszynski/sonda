from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

import httpx

from fixture_site.server import FixtureServer
from sonda import USER_AGENT
from sonda.crawler import CrawlConfig, Crawler
from sonda.db import connect


def statuses(conn: sqlite3.Connection, cid: int, status: str) -> list[str]:
    rows = conn.execute("SELECT url FROM frontier WHERE crawl_id=? AND status=?", (cid, status))
    return sorted(r["url"].split("/", 3)[-1] for r in rows)


def test_robots_blocked_paths_never_fetched(site: FixtureServer, crawled: tuple[Path, int]) -> None:
    conn = connect(crawled[0])
    blocked = statuses(conn, crawled[1], "robots")
    assert blocked == ["prywatne/tajne.html", "ukryte/zakazane.html"]
    fetched_paths = {p for _, _, p in site.log}
    assert "/prywatne/tajne.html" not in fetched_paths
    assert "/ukryte/zakazane.html" not in fetched_paths
    assert "/ukryte/dozwolone.html" in fetched_paths  # Allow exception honoured
    row = conn.execute("SELECT robots_blocked FROM crawls WHERE id=?", (crawled[1],)).fetchone()
    assert row[0] == 2


def test_honest_user_agent(site: FixtureServer, crawled: tuple[Path, int]) -> None:
    agents = {ua for _, ua, _ in site.log}
    assert agents == {USER_AGENT}
    assert "SondaBot" in USER_AGENT and "@" not in USER_AGENT


def test_dedup_by_canonical_url_and_content_hash(crawled: tuple[Path, int]) -> None:
    conn = connect(crawled[0])
    dups = statuses(conn, crawled[1], "duplicate")
    assert "kopia/o-nas.html" in dups  # same content, different URL
    assert "wyszukiwarki-druk.html" in dups  # rel=canonical alias + same content
    assert "stary-adres" in dups  # 301 to an already known page
    assert "index.html" in dups  # identical to "/"
    urls = [r[0] for r in conn.execute("SELECT url FROM pages")]
    assert len(urls) == len(set(urls))
    # utm_source variant canonicalizes onto the same URL, so it was never fetched twice
    assert not any("utm_" in u for (u,) in conn.execute("SELECT url FROM frontier"))


def test_errors_noindex_filters_recorded(crawled: tuple[Path, int]) -> None:
    conn = connect(crawled[0])
    assert statuses(conn, crawled[1], "error") == ["blad.html", "nie-istnieje.html"]
    assert statuses(conn, crawled[1], "noindex") == ["szkic.html"]
    filtered = statuses(conn, crawled[1], "filtered")
    assert "pliki/raport.pdf" in filtered
    assert any(f.startswith("o-nas") for f in filtered)  # localhost: not a seed domain


def test_sitemap_discovery(crawled: tuple[Path, int]) -> None:
    conn = connect(crawled[0])
    row = conn.execute("SELECT 1 FROM pages WHERE url LIKE '%/tylko-w-mapie.html'").fetchone()
    assert row is not None  # no page links to it; only sitemap.xml does


def test_language_and_metadata(crawled: tuple[Path, int]) -> None:
    conn = connect(crawled[0])
    row = conn.execute("SELECT * FROM pages WHERE url LIKE '%/en/search-engines.html'").fetchone()
    assert row["lang"] == "en" and row["published"] == "2025-02-20"
    assert row["title"] == "How search engines work"
    row = conn.execute("SELECT lang FROM pages WHERE url LIKE '%/krakow.html'").fetchone()
    assert row["lang"] == "pl"
    # navigation boilerplate must not be in the extracted main text
    text = conn.execute("SELECT text FROM pages WHERE url LIKE '%/krakow.html'").fetchone()[0]
    assert "Stopka witryny" not in text and "Menu:" not in text


def test_rate_limit_and_crawl_delay(site: FixtureServer, tmp_path: Path) -> None:
    site.log.clear()
    cfg = CrawlConfig(seeds=[site.base + "/"], max_pages=8, max_depth=1, delay=0.15,
                      per_domain_concurrency=4, use_sitemaps=False)  # fmt: skip
    asyncio.run(Crawler(cfg, tmp_path / "r.db").run())
    times = sorted(t for t, _, _ in site.log)
    assert len(times) >= 8
    gaps = [b - a for a, b in zip(times, times[1:], strict=False)]
    assert min(gaps) >= 0.13, gaps  # config delay (0.15) beats robots Crawl-delay (0.05)


def test_robots_crawl_delay_raises_the_delay(site: FixtureServer, tmp_path: Path) -> None:
    conn = connect(tmp_path / "d.db")
    c = Crawler(CrawlConfig(seeds=[site.base + "/"], delay=0.0), conn=conn)
    from sonda.crawler import _Host
    from sonda.robots import RobotsPolicy

    host = _Host()
    host.policy = RobotsPolicy(crawl_delay=2.0)
    assert c._delay_for(host) == 2.0
    c.config.delay = 5.0
    assert c._delay_for(host) == 5.0


def test_max_pages_and_depth(site: FixtureServer, tmp_path: Path) -> None:
    cid, conn = run_crawl_cfg(site, tmp_path, max_pages=5, max_depth=3)
    row = conn.execute("SELECT fetched, status FROM crawls WHERE id=?", (cid,)).fetchone()
    assert row["fetched"] == 5 and row["status"] == "limit"
    cid, conn = run_crawl_cfg(site, tmp_path / "d0", max_pages=100, max_depth=0, sitemaps=False)
    assert conn.execute("SELECT count(*) FROM pages").fetchone()[0] == 1


def run_crawl_cfg(site: FixtureServer, tmp: Path, **kw: object) -> tuple[int, sqlite3.Connection]:
    tmp.mkdir(exist_ok=True)
    cfg = CrawlConfig(
        seeds=[site.base + "/"],
        delay=0.0,
        max_pages=int(kw["max_pages"]),  # type: ignore[call-overload]
        max_depth=int(kw["max_depth"]),
        use_sitemaps=bool(kw.get("sitemaps", True)),
    )  # type: ignore[call-overload]
    conn = connect(tmp / "x.db")
    return asyncio.run(Crawler(cfg, conn=conn).run()), conn


def test_resume_continues_where_it_stopped(site: FixtureServer, tmp_path: Path) -> None:
    cid, conn = run_crawl_cfg(site, tmp_path, max_pages=4, max_depth=3)
    before = conn.execute("SELECT count(*) FROM pages").fetchone()[0]
    pending = conn.execute("SELECT count(*) FROM frontier WHERE status='pending'").fetchone()[0]
    assert pending > 0
    site.log.clear()
    cfg = CrawlConfig(seeds=[site.base + "/"], delay=0.0, max_pages=200, max_depth=3)
    asyncio.run(Crawler(cfg, crawl_id=cid, conn=conn).run())
    after = conn.execute("SELECT count(*) FROM pages").fetchone()[0]
    assert after > before + 10
    done_before = {p for _, _, p in site.log}
    assert "/" not in done_before  # the seed is not fetched again
    assert conn.execute("SELECT status FROM crawls WHERE id=?", (cid,)).fetchone()[0] == "done"


def test_deny_list_and_allow_list(site: FixtureServer, tmp_path: Path) -> None:
    # allow the 'localhost' alias host (same server) and deny a path-less host pattern
    cfg = CrawlConfig(seeds=[site.base + "/o-nas.html"], delay=0.0, max_depth=0,
                      allow=["localhost"], use_sitemaps=False)  # fmt: skip
    seed_cfg = CrawlConfig(seeds=[site.base + "/"], delay=0.0, max_depth=1, use_sitemaps=False,
                           allow=["localhost"], deny=["localhost"])  # fmt: skip
    conn = connect(tmp_path / "a.db")
    cid = asyncio.run(Crawler(seed_cfg, conn=conn).run())
    assert not any("localhost" in u for (u,) in conn.execute("SELECT url FROM pages"))  # deny wins
    conn2 = connect(tmp_path / "b.db")
    index_cfg = CrawlConfig(seeds=[site.base + "/"], delay=0.0, max_depth=1, use_sitemaps=False,
                            allow=["localhost"])  # fmt: skip
    asyncio.run(Crawler(index_cfg, conn=conn2).run())
    assert conn2.execute("SELECT count(*) FROM pages WHERE domain LIKE 'localhost%'").fetchone()[0] == 1
    assert cfg and cid


class _Flaky(httpx.AsyncBaseTransport):
    """503 once (with Retry-After), then OK; used to test retry behaviour."""

    def __init__(self) -> None:
        self.calls: dict[str, int] = {}

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls[path] = self.calls.get(path, 0) + 1
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/":
            if self.calls[path] == 1:
                return httpx.Response(503, headers={"Retry-After": "0"})
            body = "<html lang='en'><title>Hi</title><body><p>Hello flaky world, this is some text.</p></body></html>"
            return httpx.Response(200, text=body, headers={"content-type": "text/html"})
        return httpx.Response(404)


def test_retry_after_503(tmp_path: Path) -> None:
    t = _Flaky()
    cfg = CrawlConfig(seeds=["http://flaky.test/"], delay=0.0, use_sitemaps=False)
    conn = connect(tmp_path / "f.db")
    asyncio.run(Crawler(cfg, conn=conn, transport=t).run())
    assert t.calls["/"] == 2
    assert conn.execute("SELECT count(*) FROM pages").fetchone()[0] == 1


def test_robots_unreachable_means_do_not_crawl(tmp_path: Path) -> None:
    class Down(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            if request.url.path == "/robots.txt":
                return httpx.Response(500)
            raise AssertionError("page must not be fetched when robots.txt is 5xx")

    conn = connect(tmp_path / "x.db")
    cfg = CrawlConfig(seeds=["http://down.test/"], delay=0.0, use_sitemaps=False)
    cid = asyncio.run(Crawler(cfg, conn=conn, transport=Down()).run())
    assert conn.execute("SELECT robots_blocked FROM crawls WHERE id=?", (cid,)).fetchone()[0] == 1

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from fixture_site.server import FixtureServer
from sonda.cli import app as cli_app
from sonda.web.app import create_app


@pytest.fixture()
def client(crawled: tuple[Path, int]) -> TestClient:
    return TestClient(create_app(str(crawled[0])))


def test_search_page_renders_results_with_marks(client: TestClient) -> None:
    r = client.get("/", params={"q": "wyszukiwarce"})
    assert r.status_code == 200
    assert "<mark>wyszukiwarce</mark>" in r.text and "Wyszukiwarki internetowe" in r.text


def test_home_without_query_and_language_toggle(client: TestClient) -> None:
    assert "Uprzejmy robot" in client.get("/").text
    r = client.get("/lang/en", headers={"referer": "/"}, follow_redirects=False)
    assert r.status_code == 303 and "lang=en" in r.headers["set-cookie"]
    client.cookies.set("lang", "en")
    assert "A polite web crawler" in client.get("/").text


def test_api_search_json_and_filters(client: TestClient) -> None:
    data = client.get("/api/search", params={"q": "search engines", "lang": "en"}).json()
    assert data["total"] >= 1 and all(h["lang"] == "en" for h in data["hits"])
    empty = client.get("/api/search", params={"q": "zzzznotfound"}).json()
    assert empty["total"] == 0 and empty["hits"] == []


def test_api_snippet_is_html_safe(client: TestClient) -> None:
    hits = client.get("/api/search", params={"q": "wyszukiwarka"}).json()["hits"]
    assert hits and "<mark>" in hits[0]["snippet"]


def test_stats_page_and_api(client: TestClient) -> None:
    assert client.get("/stats").status_code == 200
    d = client.get("/api/stats", params={"limit": 5}).json()
    assert d["overview"]["pages"] >= 20 and len(d["top_words"]) == 5


def test_crawl_page_lists_finished_crawl(client: TestClient, crawled: tuple[Path, int]) -> None:
    r = client.get("/crawl")
    assert "robots" in r.text and f"#{crawled[1]}" in r.text
    prog = client.get(f"/crawl/{crawled[1]}/progress")
    assert prog.status_code == 200 and 'data-finished="true"' in prog.text
    assert client.get("/crawl/999/progress").status_code == 404
    assert client.get(f"/api/crawls/{crawled[1]}").json()["robots_blocked"] == 2


def test_crawl_rejects_bad_url(client: TestClient) -> None:
    r = client.post("/crawl", data={"seeds": "file:///etc/passwd"}, follow_redirects=False)
    assert r.status_code == 303 and "error=bad_url" in r.headers["location"]


def test_start_crawl_from_ui(site: FixtureServer, tmp_path: Path) -> None:
    with TestClient(create_app(str(tmp_path / "ui.db"))) as c:
        r = c.post(
            "/crawl",
            data={"seeds": site.base + "/", "max_pages": 6, "max_depth": 1, "delay": 0},
            follow_redirects=False,
        )
        assert r.status_code == 303
        for _ in range(100):
            prog = c.get("/crawl/1/progress")
            if 'data-finished="true"' in prog.text:
                break
            time.sleep(0.1)
        else:
            pytest.fail("crawl did not finish")
        assert c.get("/api/crawls/1").json()["fetched"] == 6


def test_cli_crawl_search_stats(site: FixtureServer, tmp_path: Path) -> None:
    db = str(tmp_path / "cli.db")
    runner = CliRunner()
    res = runner.invoke(cli_app, ["crawl", site.base + "/", "--db", db, "--delay", "0",
                                  "--max-pages", "15", "--max-depth", "2"])  # fmt: skip
    assert res.exit_code == 0, res.output
    assert "indexed=" in res.output and "robots_blocked=" in res.output
    res = runner.invoke(cli_app, ["search", "wyszukiwarka", "--db", db, "--json"])
    data = json.loads(res.output)
    assert data["total"] >= 1 and "<mark>" not in json.dumps(data)
    res = runner.invoke(cli_app, ["search", "wyszukiwarka", "--db", db])
    assert "result(s)" in res.output and "*" in res.output
    res = runner.invoke(cli_app, ["stats", "--db", db, "--top", "5"])
    assert res.exit_code == 0 and "pages=" in res.output
    assert runner.invoke(cli_app, ["crawl", "--db", db]).exit_code == 2

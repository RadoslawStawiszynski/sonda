"""Integration test: crawl, search, export, sitemap, and web UI together."""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from fixture_site.server import FixtureServer
from sonda.cli import app as cli_app
from sonda.sitemap import parse_sitemap_entries
from sonda.web.app import create_app


def test_all_features_together(site: FixtureServer, tmp_path: Path) -> None:
    """End-to-end: crawl → search (OR) → export → sitemap → web UI."""
    db = str(tmp_path / "integration.db")
    runner = CliRunner()

    # (1) Crawl the fixture site into a fresh database.
    res = runner.invoke(
        cli_app,
        ["crawl", site.base + "/", "--db", db, "--delay", "0", "--max-pages", "50", "--max-depth", "3"],
    )
    assert res.exit_code == 0, res.output
    assert "indexed=" in res.output

    # (2) OR search: total >= each single-word search.
    word_a, word_b = "wyszukiwarka", "chleb"
    res_or = runner.invoke(cli_app, ["search", f"{word_a} OR {word_b}", "--db", db, "--json"])
    assert res_or.exit_code == 0, res_or.output
    data_or = json.loads(res_or.output)
    data_a = json.loads(runner.invoke(cli_app, ["search", word_a, "--db", db, "--json"]).output)
    data_b = json.loads(runner.invoke(cli_app, ["search", word_b, "--db", db, "--json"]).output)
    assert data_or["total"] >= data_a["total"]
    assert data_or["total"] >= data_b["total"]

    # (3) Export JSONL; every search-hit URL must appear in the export.
    out_file = str(tmp_path / "export.jsonl")
    res_exp = runner.invoke(cli_app, ["export", "--db", db, "--out", out_file])
    assert res_exp.exit_code == 0, res_exp.output
    with open(out_file, encoding="utf-8") as f:
        exported_urls = {json.loads(line)["url"] for line in f if line.strip()}
    for hit in data_or["hits"]:
        assert hit["url"] in exported_urls

    # (4) Sitemap: fetch, parse, and verify the sitemap-only page is in the export.
    with httpx.Client() as client:
        r = client.get(site.base + "/sitemap.xml")
    assert r.status_code == 200
    entries = parse_sitemap_entries(r.content)
    assert len(entries) > 0
    assert any("tylko-w-mapie" in url for url, _ in entries)
    assert any("tylko-w-mapie" in u for u in exported_urls)

    # (5) Web UI: OR query returns 200 with both words marked.
    with TestClient(create_app(db)) as tc:
        r = tc.get("/", params={"q": f"{word_a} OR {word_b}"})
        assert r.status_code == 200
        marks = re.findall(r"<mark>(.*?)</mark>", r.text)
        assert any(m.startswith("wyszukiwark") for m in marks)
        assert any(m.startswith("chleb") for m in marks)

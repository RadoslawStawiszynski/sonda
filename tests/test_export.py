from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from typer.testing import CliRunner

from sonda.cli import app as cli_app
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


def test_cli_export(crawled: tuple[Path, int], tmp_path: Path) -> None:
    out = tmp_path / "export.jsonl"
    runner = CliRunner()
    res = runner.invoke(cli_app, ["export", "--db", str(crawled[0]), "--out", str(out)])
    assert res.exit_code == 0, res.output
    assert "exported=" in res.output
    n = int(res.output.split("exported=")[1].strip())
    text = out.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert len(lines) == n
    for line in lines:
        obj = json.loads(line)
        assert "url" in obj
    # Polish characters must appear literally, not as \uXXXX escapes
    assert "\\u" not in text

"""Tests for sitemap entry parsing."""

from sonda.sitemap import parse_sitemap_entries


def test_entries_with_lastmod() -> None:
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        b"<url><loc>https://example.com/a</loc>"
        b"<lastmod>2026-03-01T10:00:00+01:00</lastmod></url>"
        b"<url><loc>https://example.com/b</loc>"
        b"<lastmod>2025-12-25</lastmod></url>"
        b"</urlset>"
    )
    result = parse_sitemap_entries(xml)
    assert result == [
        ("https://example.com/a", "2026-03-01"),
        ("https://example.com/b", "2025-12-25"),
    ]


def test_entries_bad_or_missing_lastmod() -> None:
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        b"<url><loc>https://example.com/x</loc>"
        b"<lastmod>not-a-date</lastmod></url>"
        b"<url><loc>https://example.com/y</loc></url>"
        b"</urlset>"
    )
    result = parse_sitemap_entries(xml)
    assert result == [
        ("https://example.com/x", None),
        ("https://example.com/y", None),
    ]


def test_entries_index_and_garbage_are_empty() -> None:
    index_xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        b"<sitemap><loc>https://example.com/sitemap1.xml</loc></sitemap>"
        b"</sitemapindex>"
    )
    assert parse_sitemap_entries(index_xml) == []
    assert parse_sitemap_entries(b"this is not xml at all <<<") == []

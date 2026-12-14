"""Sitemap discovery and parsing (urlset and sitemapindex)."""

from __future__ import annotations

import contextlib
from datetime import datetime

from lxml import etree


def parse_sitemap(xml: bytes) -> tuple[list[str], list[str]]:
    """Return (page_urls, child_sitemap_urls). Malformed XML yields empty lists."""
    try:
        parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=True)
        root = etree.fromstring(xml, parser)
    except etree.XMLSyntaxError:
        return [], []
    if root is None:
        return [], []
    pages: list[str] = []
    children: list[str] = []
    kind = etree.QName(root).localname
    for loc in root.iter("{*}loc"):
        text = (loc.text or "").strip()
        if not text:
            continue
        (children if kind == "sitemapindex" else pages).append(text)
    return pages, children


def parse_sitemap_entries(xml: bytes) -> list[tuple[str, str | None]]:
    """Return (url, lastmod) pairs from a ``<urlset>`` sitemap.

    ``lastmod`` is ``YYYY-MM-DD`` or ``None`` when absent or unparseable.
    Returns an empty list for ``<sitemapindex>`` or malformed XML.
    """
    try:
        parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=True)
        root = etree.fromstring(xml, parser)
    except etree.XMLSyntaxError:
        return []
    if root is None:
        return []
    if etree.QName(root).localname != "urlset":
        return []
    entries: list[tuple[str, str | None]] = []
    for url_el in root.iter("{*}url"):
        loc_el = url_el.find("{*}loc")
        if loc_el is None or not (loc_text := (loc_el.text or "").strip()):
            continue
        lastmod: str | None = None
        lm_el = url_el.find("{*}lastmod")
        if lm_el is not None and (lm_text := (lm_el.text or "").strip()):
            with contextlib.suppress(ValueError):
                lastmod = datetime.fromisoformat(lm_text).date().isoformat()
        entries.append((loc_text, lastmod))
    return entries

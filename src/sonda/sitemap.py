"""Sitemap discovery and parsing (urlset and sitemapindex)."""

from __future__ import annotations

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

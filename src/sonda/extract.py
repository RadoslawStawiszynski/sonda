"""Main-content extraction, metadata, language detection and link discovery."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

import trafilatura
from langdetect import DetectorFactory
from langdetect import detect as _detect
from langdetect.lang_detect_exception import LangDetectException
from lxml import html as lhtml

DetectorFactory.seed = 0  # deterministic
_WS = re.compile(r"\s+")
_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
MIN_TEXT_CHARS = 20


@dataclass
class Extracted:
    title: str = ""
    description: str = ""
    text: str = ""
    lang: str = ""
    published: str | None = None
    canonical: str | None = None
    noindex: bool = False
    nofollow: bool = False
    links: list[str] = field(default_factory=list)

    @property
    def content_hash(self) -> str:
        return content_hash(self.text)


def content_hash(text: str) -> str:
    """Hash of whitespace/case-normalized text, so trivial variants collide."""
    norm = _WS.sub(" ", text).strip().lower()
    return hashlib.sha256(norm.encode()).hexdigest()


def detect_language(text: str, hint: str | None = None) -> str:
    """Language code: the page's <html lang> hint if sane, otherwise langdetect."""
    if hint:
        code = hint.lower().replace("_", "-").split("-")[0]
        if 2 <= len(code) <= 3 and code.isalpha():
            return code
    sample = text[:3000]
    if len(sample) < 20:
        return ""
    try:
        return str(_detect(sample))
    except LangDetectException:
        return ""


def extract(html_text: str, url: str) -> Extracted:
    """Extract main text (trafilatura), metadata and outgoing links from HTML."""
    out = Extracted()
    try:
        tree = lhtml.fromstring(html_text)
    except (ValueError, lhtml.etree.ParserError):
        return out

    title = tree.findtext(".//title") or ""
    out.title = _WS.sub(" ", title).strip()
    for meta in tree.iter("meta"):
        name = (meta.get("name") or meta.get("property") or "").lower()
        content = meta.get("content") or ""
        if name in ("description", "og:description") and not out.description:
            out.description = _WS.sub(" ", content).strip()
        elif name == "robots":
            flags = {f.strip() for f in content.lower().split(",")}
            out.noindex = "noindex" in flags or "none" in flags
            out.nofollow = "nofollow" in flags or "none" in flags
    for link in tree.iter("link"):
        if "canonical" in (link.get("rel") or "").lower().split() and link.get("href"):
            out.canonical = link.get("href")
    hint = tree.get("lang") or tree.get("{http://www.w3.org/XML/1998/namespace}lang")

    if not out.nofollow:
        for a in tree.iter("a"):
            href = a.get("href")
            if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
                continue
            if "nofollow" in (a.get("rel") or "").lower().split():
                continue
            out.links.append(href)

    doc = trafilatura.bare_extraction(
        html_text, url=url, with_metadata=True, include_comments=False, include_tables=True
    )
    text = (getattr(doc, "text", "") or "") if doc is not None else ""
    out.text = text.strip()
    if doc is not None:
        date = getattr(doc, "date", None)
        if date and _ISO_DATE.match(str(date)):
            out.published = str(date)[:10]
        if not out.title:
            out.title = getattr(doc, "title", "") or ""
    out.lang = detect_language(out.text, hint)
    return out

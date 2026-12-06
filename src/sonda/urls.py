"""URL canonicalization and domain allow/deny rules."""

from __future__ import annotations

import fnmatch
import posixpath
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

TRACKING_PARAMS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "yclid", "_ga"}
DEFAULT_PORTS = {"http": 80, "https": 443}
SKIP_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".pdf", ".zip", ".gz", ".tar",
    ".mp3", ".mp4", ".avi", ".mov", ".css", ".js", ".json", ".woff", ".woff2", ".exe", ".dmg",
}  # fmt: skip


def canonicalize(url: str, base: str | None = None) -> str | None:
    """Return a canonical absolute http(s) URL, or None if the URL is unusable.

    Lowercases scheme/host, drops fragment and default port, resolves dot segments,
    removes tracking parameters (utm_*, fbclid, ...), sorts the query string and
    normalizes percent-encoding.
    """
    url = url.strip()
    if base:
        url = urljoin(base, url)
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    host = parts.hostname.lower().rstrip(".")
    if port and port != DEFAULT_PORTS[parts.scheme]:
        host = f"{host}:{port}"
    path = posixpath.normpath(unquote(parts.path)) if parts.path else "/"
    if parts.path.endswith("/") and not path.endswith("/"):
        path += "/"
    if not path.startswith("/"):
        path = "/" + path
    if path.startswith("//"):
        path = "/" + path.lstrip("/")
    path = quote(path, safe="/:@!$&'()*+,;=-._~")
    query = urlencode(
        sorted(
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
        )
    )
    return urlunsplit((parts.scheme, host, path, query, ""))


def domain_of(url: str) -> str:
    """Host (with non-default port) of a URL."""
    return urlsplit(url).netloc.lower()


def looks_like_page(url: str) -> bool:
    """False for URLs whose extension clearly is not HTML."""
    ext = posixpath.splitext(urlsplit(url).path)[1].lower()
    return ext not in SKIP_EXTENSIONS


def _match(pattern: str, host: str) -> bool:
    pattern = pattern.strip().lower()
    hostname = host.split(":")[0]
    if "*" in pattern or "?" in pattern:
        return fnmatch.fnmatch(host, pattern) or fnmatch.fnmatch(hostname, pattern)
    if ":" in pattern:
        return host == pattern or host.endswith("." + pattern)
    return hostname == pattern or hostname.endswith("." + pattern)


class DomainRules:
    """Allow/deny lists (the successor of the old "czarna lista").

    Deny always wins. An empty allow list means "only the seed domains".
    Patterns: ``example.com`` (also matches subdomains) or globs like ``*.ads.*``.
    """

    def __init__(self, allow: list[str] | None = None, deny: list[str] | None = None) -> None:
        self.allow = [a for a in (allow or []) if a.strip()]
        self.deny = [d for d in (deny or []) if d.strip()]
        self.seed_hosts: set[str] = set()

    @staticmethod
    def load_list(path: str) -> list[str]:
        """Read one pattern per line; ``#`` starts a comment."""
        with open(path, encoding="utf-8") as fh:
            lines = (line.split("#", 1)[0].strip() for line in fh)
            return [line for line in lines if line]

    def allows(self, url: str) -> bool:
        host = domain_of(url)
        if any(_match(p, host) for p in self.deny):
            return False
        if any(_match(p, host) for p in self.allow):
            return True
        return host in self.seed_hosts

"""Polite asynchronous crawler with resumable state in SQLite."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from . import USER_AGENT, embed
from .db import connect
from .extract import Extracted, extract
from .robots import RobotsPolicy, policy_for_status
from .sitemap import parse_sitemap
from .textproc import normalize_text
from .urls import DomainRules, canonicalize, domain_of, looks_like_page

MAX_REDIRECTS = 5
MAX_RETRIES = 2
MAX_SITEMAPS = 5
MAX_SITEMAP_URLS = 500


@dataclass
class CrawlConfig:
    seeds: list[str] = field(default_factory=list)
    max_pages: int = 50
    max_depth: int = 2
    delay: float = 1.0  # minimum seconds between request starts to one host
    per_domain_concurrency: int = 2
    workers: int = 8
    allow: list[str] = field(default_factory=list)
    deny: list[str] = field(default_factory=list)
    user_agent: str = USER_AGENT
    timeout: float = 15.0
    max_bytes: int = 2_000_000
    use_sitemaps: bool = True
    embed: bool = False


class _Host:
    """Per-host politeness state."""

    def __init__(self) -> None:
        self.next_slot = 0.0
        self.inflight = 0
        self.policy: RobotsPolicy | None = None
        self.lock = asyncio.Lock()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Crawler:
    def __init__(
        self,
        config: CrawlConfig,
        db_path: str | None = None,
        *,
        crawl_id: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        conn: sqlite3.Connection | None = None,
    ) -> None:
        self.config = config
        self.conn = conn or connect(db_path)
        self.rules = DomainRules(config.allow, config.deny)
        self._transport = transport
        self._hosts: dict[str, _Host] = {}
        self._queues: dict[str, deque[tuple[str, int]]] = {}
        self._seen: set[str] = set()
        self._claimed = 0
        self._stop = False
        self.crawl_id = crawl_id
        self.resumed = crawl_id is not None
        self._prepared = False
        self._db_path = ""

    # ---- public API -------------------------------------------------------------------

    def stop(self) -> None:
        self._stop = True

    def prepare(self) -> int:
        """Create (or reopen) the crawl row so callers know the id before running."""
        if not self._prepared:
            self._open_crawl()
            self._db_path = self.conn.execute("PRAGMA database_list").fetchone()[2]
            self._prepared = True
        return self._cid

    async def run(self) -> int:
        """Run the crawl to completion; returns the crawl id."""
        self.prepare()
        for s in self.config.seeds:
            if (c := canonicalize(s)) and (h := domain_of(c)):
                self.rules.seed_hosts.add(h)
        async with httpx.AsyncClient(
            headers={"User-Agent": self.config.user_agent, "Accept": "text/html,*/*;q=0.5"},
            timeout=self.config.timeout,
            transport=self._transport,
            follow_redirects=False,
        ) as client:
            self._client = client
            if not self.resumed:
                for s in self.config.seeds:
                    await self._add(s, 0)
            else:
                self._load_pending()
            await asyncio.gather(*(self._worker() for _ in range(self.config.workers)))
        self._finish()
        if self.config.embed and embed.available():
            await asyncio.to_thread(self._embed_pages)
        return self._cid

    # ---- persistence ------------------------------------------------------------------

    @property
    def _cid(self) -> int:
        assert self.crawl_id is not None
        return self.crawl_id

    def _open_crawl(self) -> None:
        if self.crawl_id is None:
            cur = self.conn.execute(
                "INSERT INTO crawls(seeds, config, started_at) VALUES (?,?,?)",
                (json.dumps(self.config.seeds), json.dumps(asdict(self.config)), _now()),
            )
            self.crawl_id = int(cur.lastrowid or 0)
        else:
            row = self.conn.execute("SELECT * FROM crawls WHERE id=?", (self.crawl_id,)).fetchone()
            if row is None:
                raise ValueError(f"no such crawl: {self.crawl_id}")
            self.conn.execute(
                "UPDATE crawls SET status='running', finished_at=NULL WHERE id=?", (self.crawl_id,)
            )
            self._claimed = row["fetched"]
        self.conn.commit()

    def _load_pending(self) -> None:
        for row in self.conn.execute(
            "SELECT url, status, depth FROM frontier WHERE crawl_id=?", (self._cid,)
        ):
            self._seen.add(row["url"])
            if row["status"] == "pending":
                self._queues.setdefault(domain_of(row["url"]), deque()).append((row["url"], row["depth"]))

    def _bump(self, **counters: int) -> None:
        sets = ", ".join(f"{k} = {k} + ?" for k in counters)
        self.conn.execute(f"UPDATE crawls SET {sets} WHERE id=?", [*counters.values(), self._cid])
        self.conn.commit()

    def _mark(self, url: str, status: str, detail: str | None = None) -> None:
        self.conn.execute(
            "UPDATE frontier SET status=?, detail=? WHERE crawl_id=? AND url=?",
            (status, detail, self._cid, url),
        )
        self.conn.commit()

    def _finish(self) -> None:
        pending = self.conn.execute(
            "SELECT count(*) FROM frontier WHERE crawl_id=? AND status='pending'", (self._cid,)
        ).fetchone()[0]
        status = "stopped" if self._stop else ("limit" if pending else "done")
        self.conn.execute("UPDATE crawls SET status=?, finished_at=? WHERE id=?", (status, _now(), self._cid))
        self.conn.commit()

    def _embed_pages(self) -> None:
        conn = connect(self._db_path)
        try:
            embed.embed_missing(conn)
        finally:
            conn.close()

    # ---- frontier ---------------------------------------------------------------------

    async def _add(self, raw: str, depth: int, base: str | None = None) -> None:
        url = canonicalize(raw, base)
        if url is None or url in self._seen:
            return
        self._seen.add(url)
        if not looks_like_page(url) or not self.rules.allows(url):
            self.conn.execute(
                "INSERT OR IGNORE INTO frontier(crawl_id,url,depth,status,detail) "
                "VALUES (?,?,?,'filtered','domain rules or file type')",
                (self._cid, url, depth),
            )
            self._bump(filtered=1)
            return
        self.conn.execute(
            "INSERT OR IGNORE INTO frontier(crawl_id,url,depth) VALUES (?,?,?)",
            (self._cid, url, depth),
        )
        self.conn.commit()
        self._queues.setdefault(domain_of(url), deque()).append((url, depth))

    def _pop(self) -> tuple[str, int] | None:
        for domain, queue in self._queues.items():
            host = self._hosts.setdefault(domain, _Host())
            if queue and host.inflight < self.config.per_domain_concurrency:
                host.inflight += 1
                return queue.popleft()
        return None

    def _busy(self) -> bool:
        return any(q for q in self._queues.values()) or any(h.inflight for h in self._hosts.values())

    async def _worker(self) -> None:
        while not self._stop:
            item = self._pop()
            if item is None:
                if not self._busy():
                    return
                await asyncio.sleep(0.02)
                continue
            url, depth = item
            try:
                await self._process(url, depth)
            except Exception as exc:  # never let one page kill the crawl
                self._mark(url, "error", f"{type(exc).__name__}: {exc}"[:300])
                self._bump(errors=1)
            finally:
                self._hosts[domain_of(url)].inflight -= 1

    # ---- politeness -------------------------------------------------------------------

    async def _policy(self, url: str) -> RobotsPolicy:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        host = self._hosts.setdefault(parts.netloc.lower(), _Host())
        async with host.lock:
            if host.policy is not None:
                return host.policy
            status: int | None = None
            text = ""
            try:
                resp = await self._request(f"{origin}/robots.txt", parts.netloc.lower())
                status, text = resp.status_code, resp.text[:500_000]
            except httpx.HTTPError:
                status = None
            host.policy = policy_for_status(status, text, "sondabot")
            if (
                self.config.use_sitemaps
                and not self.resumed
                and parts.netloc.lower() in self.rules.seed_hosts
                and host.policy.can_fetch(f"{origin}/sitemap.xml")
            ):
                await self._discover_sitemaps(origin, host.policy)
            return host.policy

    def _delay_for(self, host: _Host) -> float:
        cd = host.policy.crawl_delay if host.policy else None
        return max(self.config.delay, cd or 0.0)

    async def _request(self, url: str, netloc: str) -> httpx.Response:
        """One rate-limited GET with a body-size cap and bounded retries."""
        host = self._hosts.setdefault(netloc, _Host())
        last_exc: Exception | None = None
        for attempt in range(MAX_RETRIES + 1):
            slot = max(time.monotonic(), host.next_slot)
            host.next_slot = slot + self._delay_for(host)
            wait = slot - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                async with self._client.stream("GET", url) as resp:
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in resp.aiter_bytes():
                        size += len(chunk)
                        chunks.append(chunk)
                        if size > self.config.max_bytes:
                            break
                    resp._content = b"".join(chunks)[: self.config.max_bytes]  # noqa: SLF001
                if resp.status_code in (429, 503) and attempt < MAX_RETRIES:
                    retry = resp.headers.get("retry-after", "")
                    pause = min(float(retry), 10.0) if retry.isdigit() else 0.5 * 2**attempt
                    host.next_slot = max(host.next_slot, time.monotonic() + pause)
                    continue
                return resp
            except httpx.TransportError as exc:
                last_exc = exc
                host.next_slot = max(host.next_slot, time.monotonic() + 0.5 * 2**attempt)
        assert last_exc is not None
        raise last_exc

    async def _discover_sitemaps(self, origin: str, policy: RobotsPolicy) -> None:
        todo = deque([(u, 0) for u in policy.sitemaps] or [(f"{origin}/sitemap.xml", 0)])
        fetched = 0
        netloc = urlsplit(origin).netloc.lower()
        while todo and fetched < MAX_SITEMAPS:
            sm_url, level = todo.popleft()
            if not self.rules.allows(sm_url) or not policy.can_fetch(sm_url):
                continue
            fetched += 1
            try:
                resp = await self._request(sm_url, netloc)
            except httpx.HTTPError:
                continue
            if resp.status_code != 200:
                continue
            pages, children = parse_sitemap(resp.content)
            if level < 2:
                todo.extend((c, level + 1) for c in children)
            for page in pages[:MAX_SITEMAP_URLS]:
                await self._add(page, 0)

    # ---- page processing --------------------------------------------------------------

    async def _process(self, url: str, depth: int) -> None:
        policy = await self._policy(url)
        if not policy.can_fetch(url):
            self._mark(url, "robots", "disallowed by robots.txt")
            self._bump(robots_blocked=1)
            return
        if self._claimed >= self.config.max_pages:
            return  # stays 'pending' so a later --resume with a higher limit continues
        self._claimed += 1

        current = url
        resp: httpx.Response | None = None
        for _ in range(MAX_REDIRECTS + 1):
            resp = await self._request(current, domain_of(current))
            loc = resp.headers.get("location")
            if resp.status_code in (301, 302, 303, 307, 308) and loc:
                target = canonicalize(loc, current)
                if target is None or not self.rules.allows(target):
                    self._mark(url, "filtered", f"redirect to {loc}")
                    self._bump(fetched=1, filtered=1)
                    return
                if not (await self._policy(target)).can_fetch(target):
                    self._mark(url, "robots", "redirect target disallowed")
                    self._bump(fetched=1, robots_blocked=1)
                    return
                if target in self._seen and target != url:
                    self._mark(url, "duplicate", f"redirects to {target}")
                    self._bump(fetched=1, duplicates=1)
                    return
                self._seen.add(target)
                current = target
                continue
            break
        assert resp is not None
        if resp.status_code >= 400 or resp.status_code in (301, 302, 303, 307, 308):
            self._mark(url, "error", f"HTTP {resp.status_code}")
            self._bump(fetched=1, errors=1)
            return
        ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype not in ("text/html", "application/xhtml+xml", ""):
            self._mark(url, "skipped", f"content-type {ctype}")
            self._bump(fetched=1)
            return

        page = await asyncio.to_thread(extract, resp.text, current)
        if depth < self.config.max_depth:
            for link in page.links:
                await self._add(link, depth + 1, current)

        store_url = current
        if page.canonical:
            canon = canonicalize(page.canonical, current)
            if canon and domain_of(canon) == domain_of(current):
                store_url = canon
        if page.noindex:
            self._mark(url, "noindex", "meta robots noindex")
            self._bump(fetched=1)
            return
        if len(page.text) < 20:
            self._mark(url, "skipped", "no extractable content")
            self._bump(fetched=1)
            return
        if self._store(store_url, page, current):
            self._mark(url, "done")
            self._bump(fetched=1, indexed=1)
        else:
            self._mark(url, "duplicate", "same canonical URL or identical content")
            self._bump(fetched=1, duplicates=1)

    def _store(self, url: str, page: Extracted, fetched_url: str) -> bool:
        """Insert or refresh a page. Returns False if it duplicates an existing page."""
        chash = page.content_hash
        existing = self.conn.execute("SELECT id, content_hash FROM pages WHERE url=?", (url,)).fetchone()
        twin = self.conn.execute(
            "SELECT 1 FROM pages WHERE content_hash=? AND url<>?", (chash, url)
        ).fetchone()
        if twin is not None:
            return False
        if existing is not None:
            if url != fetched_url:  # alias pointing at a canonical page we already hold
                return False
            if existing["content_hash"] == chash:
                self.conn.execute("UPDATE pages SET fetched_at=? WHERE id=?", (_now(), existing["id"]))
                self.conn.commit()
                return True
            self.conn.execute("DELETE FROM pages_fts WHERE rowid=?", (existing["id"],))
            self.conn.execute("DELETE FROM pages WHERE id=?", (existing["id"],))
        cur = self.conn.execute(
            "INSERT INTO pages(url,domain,title,description,lang,published,fetched_at,"
            "content_hash,text,word_count,crawl_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                url, domain_of(url), page.title, page.description, page.lang, page.published,
                _now(), chash, page.text, len(page.text.split()), self._cid,
            ),
        )  # fmt: skip
        self.conn.execute(
            "INSERT INTO pages_fts(rowid, title, body) VALUES (?,?,?)",
            (cur.lastrowid, normalize_text(page.title), normalize_text(page.text)),
        )
        self.conn.commit()
        return True

"""FastAPI application: search UI, crawl dashboard, word statistics, JSON API."""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import embed
from .. import stats as stats_mod
from ..crawler import CrawlConfig, Crawler
from ..db import connect, default_path
from ..search import search as run_search
from .i18n import LANGS, translator

HERE = Path(__file__).parent
PAGE_SIZE = 10
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_sem_cache: tuple[float, bool] = (0.0, False)


def _semantic_available() -> bool:
    global _sem_cache
    now = time.monotonic()
    if now - _sem_cache[0] > 30:
        _sem_cache = (now, embed.available())
    return _sem_cache[1]


def create_app(db_path: str | None = None) -> FastAPI:
    path = db_path or os.environ.get("SONDA_DB") or default_path()
    app = FastAPI(title="Sonda", docs_url="/api/docs", redoc_url=None)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")
    running: dict[int, Crawler] = {}
    tasks: set[asyncio.Task[int]] = set()

    def ctx(request: Request, **extra: Any) -> dict[str, Any]:
        lang = request.cookies.get("lang", "pl")
        lang = lang if lang in LANGS else "pl"
        return {"request": request, "t": translator(lang), "ui_lang": lang, **extra}

    def render(request: Request, name: str, **extra: Any) -> HTMLResponse:
        return templates.TemplateResponse(request, name, ctx(request, **extra))

    # ---- language toggle ------------------------------------------------------------
    @app.get("/lang/{code}")
    def set_lang(code: str, request: Request) -> RedirectResponse:
        back = request.headers.get("referer") or "/"
        resp = RedirectResponse(back if back.startswith(("/", str(request.base_url))) else "/", 303)
        resp.set_cookie("lang", code if code in LANGS else "pl", max_age=31_536_000, samesite="lax")
        return resp

    # ---- search ---------------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def home(
        request: Request,
        q: str = "",
        domain: str = "",
        lang: str = "",
        date_from: str = "",
        date_to: str = "",
        semantic: bool = False,
        page: int = 1,
    ) -> HTMLResponse:
        conn = connect(path)
        try:
            overview = stats_mod.overview(conn)
            domains = [d["domain"] for d in stats_mod.domains(conn)]
            result = None
            page = max(1, page)
            sem_ok = _semantic_available()
            if q.strip():
                result = run_search(
                    conn, q, limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE,
                    domain=domain or None, lang=lang or None, date_from=date_from or None,
                    date_to=date_to or None, semantic=semantic and sem_ok,
                )  # fmt: skip
        finally:
            conn.close()
        pages = ((result.total + PAGE_SIZE - 1) // PAGE_SIZE) if result else 0
        return render(
            request, "search.html", q=q, domain=domain, lang=lang, date_from=date_from,
            date_to=date_to, semantic=semantic, page=page, pages=pages, result=result,
            overview=overview, domains=domains, langs=list(overview["languages"]),
            sem_ok=sem_ok,
        )  # fmt: skip

    @app.get("/api/search")
    def api_search(
        q: str,
        limit: int = 10,
        offset: int = 0,
        domain: str | None = None,
        lang: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        semantic: bool = False,
    ) -> JSONResponse:
        conn = connect(path)
        try:
            res = run_search(
                conn, q, limit=min(max(limit, 1), 50), offset=max(offset, 0), domain=domain,
                lang=lang, date_from=date_from, date_to=date_to, semantic=semantic,
            )  # fmt: skip
        finally:
            conn.close()
        return JSONResponse(
            {
                "query": res.query, "total": res.total, "semantic_used": res.semantic_used,
                "warning": res.warning, "hits": [h.__dict__ for h in res.hits],
            }
        )  # fmt: skip

    # ---- crawl dashboard ------------------------------------------------------------
    def _crawl_view(conn: Any, crawl_id: int) -> dict[str, Any] | None:
        data = stats_mod.crawl_detail(conn, crawl_id)
        if data is not None:
            data["seed_list"] = json.loads(data["seeds"])
            data["live"] = crawl_id in running
        return data

    @app.get("/crawl", response_class=HTMLResponse)
    def crawl_page(request: Request, error: str = "") -> HTMLResponse:
        conn = connect(path)
        try:
            items = [_crawl_view(conn, c["id"]) for c in stats_mod.crawls(conn, 10)]
        finally:
            conn.close()
        return render(request, "crawl.html", crawls=items, error=error)

    @app.post("/crawl")
    async def crawl_start(
        seeds: str = Form(""),
        max_pages: int = Form(20),
        max_depth: int = Form(2),
        delay: float = Form(1.0),
        allow: str = Form(""),
        deny: str = Form(""),
    ) -> RedirectResponse:
        urls = [u.strip() for u in seeds.splitlines() if u.strip()]
        parsed = [urlsplit(u) for u in urls]
        if not urls or any(p.scheme not in ("http", "https") or not p.hostname for p in parsed):
            return RedirectResponse("/crawl?error=bad_url", 303)
        remote = any(p.hostname not in LOOPBACK for p in parsed)
        cfg = CrawlConfig(
            seeds=urls,
            max_pages=min(max(max_pages, 1), 200),
            max_depth=min(max(max_depth, 0), 4),
            delay=max(delay, 0.5) if remote else max(delay, 0.0),
            allow=[a.strip() for a in allow.replace(",", "\n").splitlines() if a.strip()],
            deny=[d.strip() for d in deny.replace(",", "\n").splitlines() if d.strip()],
        )
        cid = _launch(Crawler(cfg, path))
        return RedirectResponse(f"/crawl#crawl-{cid}", 303)

    def _launch(crawler: Crawler) -> int:
        cid = crawler.prepare()
        running[cid] = crawler

        async def runner() -> int:
            try:
                return await crawler.run()
            finally:
                running.pop(cid, None)

        task = asyncio.create_task(runner())
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return cid

    @app.get("/crawl/{crawl_id}/progress", response_class=HTMLResponse)
    def crawl_progress(request: Request, crawl_id: int) -> Response:
        conn = connect(path)
        try:
            data = _crawl_view(conn, crawl_id)
        finally:
            conn.close()
        if data is None:
            return Response(status_code=404)
        return render(request, "_progress.html", c=data)

    @app.post("/crawl/{crawl_id}/stop")
    def crawl_stop(crawl_id: int) -> RedirectResponse:
        if crawler := running.get(crawl_id):
            crawler.stop()
        return RedirectResponse("/crawl", 303)

    @app.post("/crawl/{crawl_id}/resume")
    def crawl_resume(crawl_id: int) -> RedirectResponse:
        if crawl_id not in running:
            conn = connect(path)
            row = conn.execute("SELECT config FROM crawls WHERE id=?", (crawl_id,)).fetchone()
            conn.close()
            if row is not None:
                cfg = CrawlConfig(**json.loads(row["config"]))
                cfg.max_pages = max(cfg.max_pages, 1) + 20
                _launch(Crawler(cfg, path, crawl_id=crawl_id))
        return RedirectResponse("/crawl", 303)

    @app.get("/api/crawls/{crawl_id}")
    def api_crawl(crawl_id: int) -> JSONResponse:
        conn = connect(path)
        try:
            data = stats_mod.crawl_detail(conn, crawl_id)
        finally:
            conn.close()
        if data is None:
            return JSONResponse({"error": "not found"}, status_code=404)
        return JSONResponse(data)

    # ---- statistics -----------------------------------------------------------------
    @app.get("/stats", response_class=HTMLResponse)
    def stats_page(request: Request, domain: str = "") -> HTMLResponse:
        conn = connect(path)
        try:
            overview = stats_mod.overview(conn)
            doms = stats_mod.domains(conn)
            words = stats_mod.site_top_words(conn, domain or None, limit=20)
        finally:
            conn.close()
        top = words[0][1] if words else 1
        return render(
            request, "stats.html", overview=overview, domains=doms, domain=domain,
            words=[(w, n, round(100 * n / top)) for w, n in words],
        )  # fmt: skip

    @app.get("/api/stats")
    def api_stats(domain: str | None = None, limit: int = 20) -> JSONResponse:
        conn = connect(path)
        try:
            data = {
                "overview": stats_mod.overview(conn),
                "top_words": stats_mod.site_top_words(conn, domain, limit=min(limit, 100)),
            }
        finally:
            conn.close()
        return JSONResponse(data)

    return app

"""Command line interface: sonda crawl | search | stats | embed | serve | crawls | export."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Annotated

import typer

from . import embed as embed_mod
from . import stats as stats_mod
from .crawler import CrawlConfig, Crawler
from .db import connect
from .export import iter_pages
from .search import search as run_search
from .urls import DomainRules

DEFAULT_DB = "sonda.db"
app = typer.Typer(help="Sonda: polite crawler + Polish-aware full-text search.", no_args_is_help=True)
DbOpt = Annotated[str, typer.Option("--db", envvar="SONDA_DB", help="SQLite database file.")]


def _plain(html_snippet: str, marks: bool) -> str:
    """HTML snippet -> terminal text; matched terms become *asterisks* when marks is true."""
    out = re.sub(r"</?mark>", "*" if marks else "", html_snippet)
    return out.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')


@app.command()
def crawl(
    seeds: Annotated[list[str] | None, typer.Argument(help="Start URLs.")] = None,
    db: DbOpt = DEFAULT_DB,
    max_pages: Annotated[int, typer.Option(help="Stop after this many fetched pages.")] = 50,
    max_depth: Annotated[int, typer.Option(help="Link depth from the seeds.")] = 2,
    delay: Annotated[float, typer.Option(help="Seconds between requests to one host.")] = 1.0,
    concurrency: Annotated[int, typer.Option(help="Parallel requests per host.")] = 2,
    allow: Annotated[list[str] | None, typer.Option(help="Extra allowed domain (repeatable).")] = None,
    deny: Annotated[list[str] | None, typer.Option(help="Denied domain/glob (repeatable).")] = None,
    deny_file: Annotated[str | None, typer.Option(help="File with one denied domain per line.")] = None,
    no_sitemap: Annotated[bool, typer.Option(help="Do not read sitemaps.")] = False,
    embed: Annotated[bool, typer.Option(help="Embed pages with Ollama afterwards.")] = False,
    resume: Annotated[int | None, typer.Option(help="Resume crawl with this id.")] = None,
) -> None:
    """Crawl sites politely (robots.txt, crawl-delay and rate limits are always obeyed)."""
    conn = connect(db)
    if resume is not None:
        row = conn.execute("SELECT config FROM crawls WHERE id=?", (resume,)).fetchone()
        if row is None:
            typer.echo(f"No crawl with id {resume}.", err=True)
            raise typer.Exit(1)
        cfg = CrawlConfig(**json.loads(row["config"]))
        cfg.max_pages = max_pages if max_pages != 50 else cfg.max_pages
    else:
        if not seeds:
            typer.echo("Give at least one start URL (or --resume ID).", err=True)
            raise typer.Exit(2)
        denied = list(deny or [])
        if deny_file:
            denied += DomainRules.load_list(deny_file)
        cfg = CrawlConfig(
            seeds=seeds, max_pages=max_pages, max_depth=max_depth, delay=delay,
            per_domain_concurrency=concurrency, allow=list(allow or []), deny=denied,
            use_sitemaps=not no_sitemap, embed=embed,
        )  # fmt: skip
    crawler = Crawler(cfg, crawl_id=resume, conn=conn)
    try:
        cid = asyncio.run(crawler.run())
    except KeyboardInterrupt:
        typer.echo("Interrupted; resume with --resume.", err=True)
        raise typer.Exit(130) from None
    d = stats_mod.crawl_detail(conn, cid)
    assert d is not None
    typer.echo(
        f"crawl #{cid} {d['status']}: fetched={d['fetched']} indexed={d['indexed']} "
        f"duplicates={d['duplicates']} robots_blocked={d['robots_blocked']} "
        f"filtered={d['filtered']} errors={d['errors']} pending={d['pending']}"
    )


@app.command()
def search(
    query: Annotated[str, typer.Argument(help='Words, "phrases", prefix*, -exclude, site:, lang:')],
    db: DbOpt = DEFAULT_DB,
    limit: Annotated[int, typer.Option("--limit", "-n")] = 10,
    domain: Annotated[str | None, typer.Option(help="Only this domain.")] = None,
    lang: Annotated[str | None, typer.Option(help="Only this language code (pl, en).")] = None,
    since: Annotated[str | None, typer.Option(help="From date YYYY-MM-DD.")] = None,
    until: Annotated[str | None, typer.Option(help="To date YYYY-MM-DD.")] = None,
    semantic: Annotated[bool, typer.Option(help="Re-rank with Ollama embeddings.")] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Search the index (BM25, Polish-aware)."""
    conn = connect(db)
    res = run_search(
        conn, query, limit=limit, domain=domain, lang=lang, date_from=since, date_to=until,
        semantic=semantic,
    )  # fmt: skip
    if as_json:
        typer.echo(json.dumps(
            {"total": res.total, "semantic_used": res.semantic_used, "warning": res.warning,
             "hits": [{**h.__dict__, "snippet": _plain(h.snippet, False)} for h in res.hits]},
            ensure_ascii=False, indent=2,
        ))  # fmt: skip
        return
    typer.echo(f"{res.total} result(s)" + (f"  [{res.warning}]" if res.warning else ""))
    for i, h in enumerate(res.hits, 1):
        typer.echo(f"\n{i}. {h.title}  ({h.lang or '?'}, score {h.score:.2f})\n   {h.url}")
        typer.echo(f"   {_plain(h.snippet, True)}")


@app.command()
def stats(
    db: DbOpt = DEFAULT_DB,
    domain: Annotated[str | None, typer.Option(help="Top words for this domain.")] = None,
    top: Annotated[int, typer.Option(help="How many words.")] = 20,
) -> None:
    """Index overview and the most frequent words per site."""
    conn = connect(db)
    o = stats_mod.overview(conn)
    typer.echo(
        f"pages={o['pages']} domains={o['domains']} words={o['words']} "
        f"languages={o['languages']} embedded={o['embedded']}"
    )
    for d in stats_mod.domains(conn):
        if domain and d["domain"] != domain:
            continue
        typer.echo(f"\n{d['domain']}: {d['pages']} pages, {d['words']} words")
        words = stats_mod.site_top_words(conn, d["domain"], limit=top)
        typer.echo("  " + ", ".join(f"{w} ({n})" for w, n in words))


@app.command()
def export(
    db: DbOpt = DEFAULT_DB,
    out: Annotated[str, typer.Option("--out", help="Output JSONL file (required).")] = "",
    domain: Annotated[str | None, typer.Option(help="Only this domain (and subdomains).")] = None,
) -> None:
    """Export pages as JSONL (one JSON object per line, UTF-8)."""
    if not out:
        typer.echo("--out is required.", err=True)
        raise typer.Exit(2)
    conn = connect(db)
    n = 0
    with open(out, "w", encoding="utf-8") as f:
        for page in iter_pages(conn, domain=domain):
            f.write(json.dumps(page, ensure_ascii=False) + "\n")
            n += 1
    typer.echo(f"exported={n}")


@app.command("crawls")
def list_crawls(db: DbOpt = DEFAULT_DB) -> None:
    """List past crawls (use the id with `crawl --resume`)."""
    for c in stats_mod.crawls(connect(db)):
        typer.echo(
            f"#{c['id']} {c['status']:<8} fetched={c['fetched']} indexed={c['indexed']} "
            f"errors={c['errors']} {c['seeds']}"
        )


@app.command("embed")
def embed_cmd(db: DbOpt = DEFAULT_DB) -> None:
    """Compute missing page embeddings with Ollama (optional feature)."""
    if not embed_mod.available():
        typer.echo(f"Ollama / model {embed_mod.MODEL} not reachable at {embed_mod.OLLAMA_URL}.", err=True)
        raise typer.Exit(1)
    n = embed_mod.embed_missing(connect(db))
    typer.echo(f"embedded {n} page(s)")


@app.command()
def serve(
    db: DbOpt = DEFAULT_DB,
    host: Annotated[
        str, typer.Option(help="Bind address (keep 127.0.0.1 unless you know why).")
    ] = "127.0.0.1",
    port: int = 8000,
) -> None:
    """Start the web UI (search page + crawl dashboard)."""
    import os

    import uvicorn

    os.environ["SONDA_DB"] = db
    uvicorn.run("sonda.web.app:create_app", factory=True, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    app()

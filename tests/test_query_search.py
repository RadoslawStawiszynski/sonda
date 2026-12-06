from __future__ import annotations

import sqlite3

from sonda.query import parse_query
from sonda.search import make_snippet, search


def test_parse_query_kinds() -> None:
    q = parse_query('wyszukiwarki "język polski" krak* -chleb site:a.pl lang:pl')
    kinds = [(t.kind, t.negated) for t in q.terms]
    assert kinds == [("word", False), ("phrase", False), ("prefix", False), ("word", True)]
    assert q.site == "a.pl" and q.lang == "pl"
    expr = q.match_expression()
    assert expr is not None and "NOT" in expr and '"krak" *' in expr


def test_parse_query_garbage_never_raises() -> None:
    for raw in ["", '"', "***", "- -", "AND OR NOT", '"unclosed phrase', "(((", "a:b"]:
        parse_query(raw).match_expression()


def test_only_negation_has_no_expression() -> None:
    assert parse_query("-chleb").match_expression() is None


def test_snippet_highlights_inflected_forms_and_escapes() -> None:
    text = "Intro <script>alert(1)</script>. Dobra wyszukiwarka radzi sobie z odmianą: o wyszukiwarkach i wyszukiwarce."
    s = make_snippet(text, parse_query("wyszukiwarka"))
    assert "<mark>wyszukiwarka</mark>" in s
    assert "<mark>wyszukiwarkach</mark>" in s and "<mark>wyszukiwarce</mark>" in s
    assert "<script>" not in s and "&lt;script&gt;" in s


def test_snippet_picks_dense_window_and_truncates() -> None:
    filler = "lorem ipsum dolor sit amet " * 40
    text = f"kot {filler} pies i kot razem na dywanie {filler}"
    s = make_snippet(text, parse_query("pies kot"), width=80)
    assert "<mark>pies</mark>" in s and "<mark>kot</mark>" in s
    assert s.startswith("…") and s.endswith("…")
    assert len(s) < 200


def test_snippet_without_match_returns_start() -> None:
    assert make_snippet("Zwykły tekst bez trafień", parse_query("xyz")).startswith("Zwykły")


def test_snippet_phrase_and_prefix() -> None:
    s = make_snippet("Kraków leży nad Wisłą. Krakowie często pada.", parse_query("krak*"))
    assert "<mark>Kraków</mark>" in s and "<mark>Krakowie</mark>" in s


# ---- against the crawled fixture index ----------------------------------------------


def urls(res) -> list[str]:  # type: ignore[no-untyped-def]
    return [h.url.split("/", 3)[-1] for h in res.hits]


def test_inflection_finds_all_forms(conn: sqlite3.Connection) -> None:
    res = search(conn, "wyszukiwarce")
    assert "wyszukiwarki.html" in urls(res)
    assert "historia-wyszukiwarek.html" in urls(res)


def test_diacritics_folding(conn: sqlite3.Connection) -> None:
    assert "jezyk-polski.html" in urls(search(conn, "zolc"))
    assert "krakow.html" in urls(search(conn, "krakow"))
    assert "krakow.html" in urls(search(conn, "Kraków"))


def test_title_match_outranks_body_match(conn: sqlite3.Connection) -> None:
    res = search(conn, "krakow lang:pl")
    assert urls(res)[0] == "krakow.html"
    assert res.hits[0].score > res.hits[-1].score


def test_bm25_scores_descend(conn: sqlite3.Connection) -> None:
    scores = [h.score for h in search(conn, "wyszukiwarka", limit=20).hits]
    assert scores == sorted(scores, reverse=True) and len(scores) >= 3


def test_phrase_query_requires_adjacency(conn: sqlite3.Connection) -> None:
    assert "jezyk-polski.html" in urls(search(conn, '"język polski"'))
    assert search(conn, '"polski język"').total == 0 or "jezyk-polski.html" not in urls(
        search(conn, '"polski język"')
    )


def test_prefix_query(conn: sqlite3.Connection) -> None:
    assert "krakow.html" in urls(search(conn, "krak*"))
    assert "astronomia.html" in urls(search(conn, "astron*"))


def test_negation(conn: sqlite3.Connection) -> None:
    with_ = urls(search(conn, "chleb", limit=30))
    without = urls(search(conn, "chleb -piekarnik", limit=30))
    assert "blog/post-2.html" in with_ and "blog/post-2.html" not in without


def test_filters(conn: sqlite3.Connection) -> None:
    en = search(conn, "search engines", lang="en")
    assert en.total >= 1 and all(h.lang == "en" for h in en.hits)
    assert search(conn, "wyszukiwarka", lang="en").total == 0
    host = search(conn, "krakow").hits[0].domain
    assert search(conn, "krakow", domain=host).total >= 1
    assert search(conn, "krakow", domain="nie.ma.pl").total == 0
    dated = search(conn, "wyszukiwarka", date_from="2025-03-01", date_to="2025-12-31")
    assert "historia-wyszukiwarek.html" in urls(dated) and "wyszukiwarki.html" not in urls(dated)
    assert search(conn, "krakow site:" + host).total >= 1


def test_blocked_and_noindex_pages_are_not_indexed(conn: sqlite3.Connection) -> None:
    for word in ("zablokowanetajemnice", "zablokowanypanel", "zakazanatresc", "unikatoweslowoszkic"):
        assert search(conn, word).total == 0, word
    assert search(conn, "wyjatekallowdozwolony").total == 1  # explicit Allow exception


def test_pagination(conn: sqlite3.Connection) -> None:
    a = search(conn, "strona", limit=3, offset=0)
    b = search(conn, "strona", limit=3, offset=3)
    assert a.total == b.total and not ({h.url for h in a.hits} & {h.url for h in b.hits})


def test_hostile_query_is_safe(conn: sqlite3.Connection) -> None:
    for raw in ['"', "'; DROP TABLE pages; --", "NEAR(a b)", "a OR", "*", "title:x"]:
        search(conn, raw)
    assert conn.execute("SELECT count(*) FROM pages").fetchone()[0] > 0

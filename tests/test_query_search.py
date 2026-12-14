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


def test_parse_query_or() -> None:
    # Basic OR between two positive terms
    q = parse_query("kot OR pies dom")
    assert len(q.terms) == 3
    assert q.terms[0].or_prev is False
    assert q.terms[1].or_prev is True
    assert q.terms[2].or_prev is False

    # OR at the beginning is ignored
    q2 = parse_query("OR kot pies")
    assert len(q2.terms) == 2
    assert q2.terms[0].or_prev is False
    assert q2.terms[1].or_prev is False

    # OR at the end is ignored
    q3 = parse_query("kot OR")
    assert len(q3.terms) == 1
    assert q3.terms[0].or_prev is False

    # Double OR is ignored
    q4 = parse_query("kot OR OR pies")
    assert len(q4.terms) == 2
    assert q4.terms[0].or_prev is False
    assert q4.terms[1].or_prev is False

    # OR before a negated term is ignored
    q5 = parse_query("kot OR -pies")
    assert len(q5.terms) == 2
    assert q5.terms[0].or_prev is False
    assert q5.terms[1].negated is True

    # lowercase 'or' is a regular word, not an operator
    q6 = parse_query("kot or pies")
    assert len(q6.terms) == 3
    assert all(t.or_prev is False for t in q6.terms)


def test_or_match_expression() -> None:
    q = parse_query("kot OR pies dom")
    assert q.match_expression() == '("kot" OR "pie") "dom"'

    # Without OR: identical to previous behaviour
    q2 = parse_query("kot pies")
    assert q2.match_expression() == '"kot" "pie"'

    # Multiple OR in a row form one group
    q3 = parse_query("kot OR pies OR mysz dom")
    assert q3.match_expression() == '("kot" OR "pie" OR "mysz") "dom"'

    # OR combined with negation
    q4 = parse_query("kot OR pies -chleb")
    expr = q4.match_expression()
    assert expr is not None
    assert '("kot" OR "pie")' in expr
    assert "NOT" in expr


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


def test_or_snippet_marks_both_terms() -> None:
    text = "Wyszukiwarka internetowa i sitemapowyskarb to dwa różne pojęcia."
    s = make_snippet(text, parse_query("wyszukiwarka OR sitemapowyskarb"))
    assert "<mark>Wyszukiwarka</mark>" in s
    assert "<mark>sitemapowyskarb</mark>" in s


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


def test_or_query_unions_results(conn: sqlite3.Connection) -> None:
    a = search(conn, "wyszukiwarka", limit=50)
    b = search(conn, "sitemapowyskarb", limit=50)
    ab = search(conn, "wyszukiwarka OR sitemapowyskarb", limit=50)
    assert a.total > 0 and b.total > 0
    assert ab.total >= max(a.total, b.total)
    assert ab.total <= a.total + b.total
    urls_a = {h.url for h in a.hits}
    urls_b = {h.url for h in b.hits}
    urls_ab = {h.url for h in ab.hits}
    assert urls_a <= urls_ab
    assert urls_b <= urls_ab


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

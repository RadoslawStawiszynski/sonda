from sonda.extract import content_hash, detect_language, extract
from sonda.sitemap import parse_sitemap

HTML = """<!doctype html><html lang="pl-PL"><head><title> Tytuł  strony </title>
<meta name="description" content="Krótki opis"><meta name="date" content="2025-03-04">
<link rel="canonical" href="/kanon"></head><body><nav>Menu Menu Menu</nav>
<article><h1>Nagłówek</h1><p>To jest dość długi akapit o wyszukiwarkach internetowych. Drugie zdanie jest tutaj.</p>
<p>Kolejny akapit tekstu głównego z informacją dla czytelnika.</p>
<a href="/a">A</a> <a href="#x">anchor</a> <a href="mailto:x@y.pl">mail</a> <a href="/b" rel="nofollow">B</a></article>
<footer>Stopka</footer></body></html>"""


def test_extract_metadata_and_links() -> None:
    e = extract(HTML, "https://x.pl/")
    assert e.title == "Tytuł strony" and e.description == "Krótki opis"
    assert e.published == "2025-03-04" and e.lang == "pl"
    assert e.canonical == "/kanon"
    assert e.links == ["/a"]  # no anchors, mailto or nofollow
    assert "wyszukiwarkach" in e.text and "Stopka" not in e.text


def test_meta_robots_flags() -> None:
    e = extract(
        "<html><head><meta name='robots' content='noindex, nofollow'></head><body><p>x</p><a href='/a'>a</a></body></html>",
        "https://x.pl/",
    )
    assert e.noindex and e.nofollow and e.links == []


def test_detect_language_without_hint() -> None:
    assert detect_language("Dzisiaj pogoda w Krakowie jest naprawdę ładna i słoneczna.") == "pl"
    assert detect_language("The weather in London today is really nice and sunny.") == "en"
    assert detect_language("ok") == ""


def test_content_hash_ignores_whitespace_and_case() -> None:
    assert content_hash("Ala  ma\nkota") == content_hash("ala ma kota")
    assert content_hash("Ala ma kota") != content_hash("Ala ma psa")


def test_parse_sitemap_urlset_index_and_garbage() -> None:
    urlset = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://a.pl/1</loc></url><url><loc> https://a.pl/2 </loc></url></urlset>'
    assert parse_sitemap(urlset) == (["https://a.pl/1", "https://a.pl/2"], [])
    index = b'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>https://a.pl/s2.xml</loc></sitemap></sitemapindex>'
    assert parse_sitemap(index) == ([], ["https://a.pl/s2.xml"])
    assert parse_sitemap(b"not xml at all") == ([], [])

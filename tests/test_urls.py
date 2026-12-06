from sonda.urls import DomainRules, canonicalize, looks_like_page


def test_canonicalize_basics() -> None:
    assert canonicalize("HTTP://Example.COM:80/a/./b/../c?b=2&a=1#frag") == "http://example.com/a/c?a=1&b=2"
    assert canonicalize("https://example.com") == "https://example.com/"
    assert canonicalize("https://example.com:8443/x") == "https://example.com:8443/x"


def test_canonicalize_strips_tracking_and_resolves_relative() -> None:
    assert canonicalize("/p?utm_source=x&id=3&fbclid=abc", "https://a.pl/dir/") == "https://a.pl/p?id=3"
    assert canonicalize("../o-nas.html", "https://a.pl/blog/post.html") == "https://a.pl/o-nas.html"


def test_canonicalize_rejects_non_http() -> None:
    assert canonicalize("mailto:a@b.pl") is None
    assert canonicalize("ftp://x.pl/") is None
    assert canonicalize("javascript:void(0)") is None


def test_canonicalize_is_idempotent_and_keeps_trailing_slash() -> None:
    once = canonicalize("https://a.pl/x/y/?q=zażółć")
    assert once is not None and "/x/y/?q=" in once
    assert canonicalize(once) == once


def test_looks_like_page() -> None:
    assert looks_like_page("https://a.pl/x.html")
    assert looks_like_page("https://a.pl/x")
    assert not looks_like_page("https://a.pl/x.PDF")


def test_domain_rules_seed_allow_deny() -> None:
    rules = DomainRules(allow=["partner.pl"], deny=["*.ads.*", "evil.com"])
    rules.seed_hosts.add("moja.pl")
    assert rules.allows("https://moja.pl/a")
    assert not rules.allows("https://inna.pl/a")  # not a seed, not allowed
    assert rules.allows("https://blog.partner.pl/a")  # subdomain of allowed
    assert not rules.allows("https://x.ads.net/a")  # glob deny
    assert not rules.allows("https://sub.evil.com/")


def test_deny_beats_allow_and_seed() -> None:
    rules = DomainRules(allow=["a.pl"], deny=["a.pl"])
    rules.seed_hosts.add("a.pl")
    assert not rules.allows("https://a.pl/")


def test_load_list_ignores_comments(tmp_path) -> None:  # type: ignore[no-untyped-def]
    f = tmp_path / "deny.txt"
    f.write_text("# komentarz\nevil.com\n\nads.net # reklamy\n", encoding="utf-8")
    assert DomainRules.load_list(str(f)) == ["evil.com", "ads.net"]

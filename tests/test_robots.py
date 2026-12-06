from sonda.robots import RobotsPolicy, policy_for_status

ROBOTS = """
User-agent: *
Disallow: /prywatne/
Disallow: /*.pdf$
Disallow: /search?
Allow: /prywatne/otwarte.html
Crawl-delay: 2.5

User-agent: SondaBot
Disallow: /tylko-sonda/
Crawl-delay: 4

User-agent: BadBot
Disallow: /

Sitemap: https://x.pl/sitemap.xml
"""


def test_specific_group_wins_over_star() -> None:
    p = RobotsPolicy.parse(ROBOTS, "sondabot")
    assert p.crawl_delay == 4.0
    assert not p.can_fetch("https://x.pl/tylko-sonda/a")
    assert p.can_fetch("https://x.pl/prywatne/a")  # '*' group does not apply to us


def test_star_group_rules_and_wildcards() -> None:
    p = RobotsPolicy.parse(ROBOTS, "otherbot")
    assert p.crawl_delay == 2.5
    assert not p.can_fetch("https://x.pl/prywatne/a.html")
    assert p.can_fetch("https://x.pl/prywatne/otwarte.html")  # longer Allow beats Disallow
    assert not p.can_fetch("https://x.pl/docs/a.pdf")
    assert p.can_fetch("https://x.pl/docs/a.pdf.html")  # '$' anchors the end
    assert not p.can_fetch("https://x.pl/search?q=1")
    assert p.can_fetch("https://x.pl/")


def test_blocked_bot_and_sitemaps() -> None:
    p = RobotsPolicy.parse(ROBOTS, "badbot")
    assert not p.can_fetch("https://x.pl/anything")
    assert p.sitemaps == ["https://x.pl/sitemap.xml"]


def test_empty_disallow_allows_all_and_comments_ignored() -> None:
    p = RobotsPolicy.parse("User-agent: *\nDisallow:  # nothing\n")
    assert p.can_fetch("https://x.pl/a")


def test_status_mapping() -> None:
    assert policy_for_status(404).can_fetch("https://x.pl/a")  # no robots.txt: allowed
    assert not policy_for_status(503).can_fetch("https://x.pl/a")  # server error: stay away
    assert not policy_for_status(None).can_fetch("https://x.pl/a")  # unreachable
    assert not policy_for_status(200, "User-agent: *\nDisallow: /").can_fetch("https://x.pl/a")

"""A small RFC 9309 robots.txt parser (wildcards, longest-match, Crawl-delay, Sitemap)."""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass
class _Rule:
    allow: bool
    pattern: str
    regex: re.Pattern[str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        anchored = self.pattern.endswith("$")
        body = re.escape(self.pattern.rstrip("$")).replace(r"\*", ".*")
        self.regex = re.compile(body + ("$" if anchored else ""))

    @property
    def specificity(self) -> int:
        return len(self.pattern)


@dataclass
class RobotsPolicy:
    """Parsed robots.txt for one product token (our user agent)."""

    rules: list[_Rule] = field(default_factory=list)
    crawl_delay: float | None = None
    sitemaps: list[str] = field(default_factory=list)
    allow_all: bool = False
    disallow_all: bool = False

    @classmethod
    def parse(cls, text: str, agent: str = "sondabot") -> RobotsPolicy:
        agent = agent.lower()
        groups: list[tuple[list[str], list[tuple[str, str]]]] = []
        sitemaps: list[str] = []
        current_agents: list[str] = []
        current_rules: list[tuple[str, str]] = []
        in_rules = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (p.strip() for p in line.split(":", 1))
            key = key.lower()
            if key == "sitemap":
                if value:
                    sitemaps.append(value)
            elif key == "user-agent":
                if in_rules:
                    groups.append((current_agents, current_rules))
                    current_agents, current_rules, in_rules = [], [], False
                current_agents.append(value.lower())
            elif key in ("allow", "disallow", "crawl-delay"):
                in_rules = True
                current_rules.append((key, value))
        if current_agents:
            groups.append((current_agents, current_rules))

        # Most specific matching group wins: our token beats "*".
        chosen: list[tuple[str, str]] | None = None
        best = -1
        for agents, rules in groups:
            for a in agents:
                score = len(a) if a != "*" and a in agent else (0 if a == "*" else -1)
                if score > best:
                    best, chosen = score, rules
        policy = cls(sitemaps=sitemaps)
        for key, value in chosen or []:
            if key == "crawl-delay":
                with contextlib.suppress(ValueError):
                    policy.crawl_delay = max(0.0, float(value))
            elif value:  # empty Disallow = allow everything
                policy.rules.append(_Rule(key == "allow", value))
        return policy

    def can_fetch(self, url: str) -> bool:
        if self.disallow_all:
            return False
        if self.allow_all:
            return True
        parts = urlsplit(url)
        target = parts.path or "/"
        if parts.query:
            target += "?" + parts.query
        best: _Rule | None = None
        for rule in self.rules:
            if rule.regex.match(target) and (
                best is None
                or rule.specificity > best.specificity
                or (rule.specificity == best.specificity and rule.allow)
            ):
                best = rule
        return best.allow if best else True


def policy_for_status(status: int | None, text: str = "", agent: str = "sondabot") -> RobotsPolicy:
    """Map a robots.txt HTTP result to a policy (RFC 9309 section 2.3.1).

    2xx: parse. 4xx: no restrictions. 5xx / unreachable: assume full disallow.
    """
    if status is not None and 200 <= status < 300:
        return RobotsPolicy.parse(text, agent)
    if status is not None and 400 <= status < 500:
        return RobotsPolicy(allow_all=True)
    return RobotsPolicy(disallow_all=True)

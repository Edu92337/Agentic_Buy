"""RFC 9309 robots parsing (wildcards, `$`, longest match) and the AI opt-out policy, on real robots.txt files."""

from __future__ import annotations

from pathlib import Path

from browser.sources.base import ROBOTS_UA
from browser.sources.robots import Robots

FIX = Path(__file__).parent / "fixtures"


def _load(name: str) -> Robots:
    return Robots((FIX / name).read_text(encoding="utf-8", errors="replace"))


def test_buscape_search_is_disallowed_by_wildcard_and_site_opts_out_of_ai() -> None:
    r = _load("robots_buscape.txt")
    assert not r.allowed("/search?q=iphone+17", ROBOTS_UA)  # `Disallow: *?q=`
    assert r.allowed("/celular/celular-apple-iphone-17-256gb", ROBOTS_UA)
    assert not r.allowed("/lead?x=1", ROBOTS_UA)  # `Disallow: /lead*`
    assert r.ai_optout()  # ClaudeBot / Claude-User / GPTBot … Disallow: /


def test_casaevideo_api_is_disallowed() -> None:
    r = _load("robots_casaevideo.txt")
    assert not r.allowed("/api/catalog_system/pub/products/search?ft=a&_from=0&_to=29", ROBOTS_UA)


def test_americanas_allows_catalog_and_welcomes_ai() -> None:
    r = _load("robots_americanas.txt")
    assert r.allowed("/api/catalog_system/pub/products/search?ft=iphone%2017&_from=0&_to=29", ROBOTS_UA)
    assert not r.allowed("/checkout/cart", ROBOTS_UA)
    assert not r.ai_optout()
    assert r.content_signal.get("ai-input") == "yes"


def test_longest_match_allow_wins_ties_and_dollar_anchor() -> None:
    r = Robots("User-agent: *\nDisallow: /p\nAllow: /p$\nDisallow: /a/\nAllow: /a/b\nDisallow: /x\nAllow: /x\n")
    assert r.allowed("/p", "bot") and not r.allowed("/page", "bot")
    assert r.allowed("/a/b/c", "bot") and not r.allowed("/a/c", "bot")
    assert r.allowed("/x", "bot")  # same length: Allow wins
    assert r.allowed("/anything-else", "bot")


def test_specific_group_beats_star_and_content_signal_optout() -> None:
    r = Robots("User-agent: *\nDisallow: /\n\nUser-agent: agenticbuyreader\nAllow: /\n")
    assert r.allowed("/busca/x", ROBOTS_UA) and not r.allowed("/busca/x", "otherbot")
    assert Robots("User-agent: *\nAllow: /\nContent-Signal: search=yes, ai-input=no\n").ai_optout()
    assert not Robots("User-agent: GPTBot\nDisallow: /private\n").ai_optout()  # partial block is not an opt-out
    assert Robots("").allowed("/x", ROBOTS_UA)

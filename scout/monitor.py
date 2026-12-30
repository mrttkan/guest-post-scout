from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse

from bs4 import BeautifulSoup


@dataclass
class LinkStatus:
    page: str
    found: bool
    href: str | None
    rel: str | None
    status: int | None
    error: str | None


def check_link(html: str, target_host: str = "example.com") -> tuple[bool, str | None, str | None]:
    """Find a link to the target host."""
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        if (urlparse(a["href"]).hostname or "").lower() in {
            target_host.lower(),
            "www." + target_host.lower(),
        }:
            rel = a.get("rel")
            return True, a["href"], " ".join(rel) if isinstance(rel, list) else rel
    return False, None, None


def monitor_urls(
    pages: list[str], fetch: Callable[[str], tuple[int, str]], target_host: str = "example.com"
) -> list[LinkStatus]:
    """Check each page through an injected fetch function."""
    results = []
    for page in pages:
        try:
            status, html = fetch(page)
            found, href, rel = check_link(html, target_host)
            results.append(LinkStatus(page, found, href, rel, status, None))
        except Exception as exc:
            results.append(LinkStatus(page, False, None, None, None, type(exc).__name__))
    return results

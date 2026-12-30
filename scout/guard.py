from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass
class GuardResult:
    ok: bool
    problems: list[str]
    max_similarity: float


def find_links(text: str) -> list[str]:
    """Extract HTTP(S) URLs from text."""
    return re.findall(r"https?://[^\s)\]}>\"']+", text)


def shingles(text: str, n: int = 5) -> set[tuple[str, ...]]:
    """Return lowercase word n-grams."""
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + n]) for i in range(max(0, len(words) - n + 1))}


def similarity(a: str, b: str, n: int = 5) -> float:
    """Calculate word n-gram Jaccard similarity."""
    x, y = shingles(a, n), shingles(b, n)
    return len(x & y) / len(x | y) if x and y else 0.0


def guard_article(
    text: str,
    sources: list[str],
    banned: list[str],
    threshold: float = 0.25,
    target_host: str = "example.com",
) -> GuardResult:
    """Check outbound hosts, banned terms, and source similarity."""
    problems = []
    target = target_host.lower()
    for link in find_links(text):
        host = (urlparse(link).hostname or "").lower()
        if host not in {target, "www." + target}:
            problems.append(f"non-target link: {link}")
    for term in banned:
        if term.lower() in text.lower():
            problems.append(f"banned term: {term}")
    maximum = max((similarity(text, s) for s in sources), default=0.0)
    if maximum > threshold:
        problems.append(f"too similar to source ({maximum:.2f})")
    return GuardResult(not problems, problems, maximum)

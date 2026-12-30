from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Callable
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from scout.models import Signals

Fetch = Callable[[str], tuple[int, str]]
OFFTOPIC = (
    "casino",
    "betting",
    "gambling",
    "poker",
    "cbd",
    "vape",
    "escort",
    "adult",
    "payday loan",
    "essay writing",
    "viagra",
    "forex signals",
    "dating",
)
UA = "GuestPostScout/0.1"


def parse_sitemap_latest(xml: str) -> str | None:
    """Return the newest sitemap lastmod date."""
    values = []
    try:
        for el in ET.fromstring(xml).iter():
            if el.tag.endswith("lastmod") and el.text:
                values.append(datetime.fromisoformat(el.text.strip().replace("Z", "+00:00")).date())
    except (ET.ParseError, ValueError):
        return None
    return max(values).isoformat() if values else None


def parse_rss_latest(xml: str) -> str | None:
    """Return newest RSS or Atom post date."""
    soup = BeautifulSoup(xml, "html.parser")
    values = []
    for tag in soup.find_all(True):
        if tag.name.lower() not in {"pubdate", "updated", "published"}:
            continue
        try:
            dt = (
                parsedate_to_datetime(tag.get_text(strip=True))
                if tag.name.lower() == "pubdate"
                else datetime.fromisoformat(tag.get_text(strip=True).replace("Z", "+00:00"))
            )
            values.append(dt.date())
        except (ValueError, TypeError):
            pass
    return max(values).isoformat() if values else None


def parse_time_tags(html: str) -> str | None:
    """Return the newest ISO date found in ``<time datetime>`` tags (blog listings, articles)."""
    values = []
    for tag in BeautifulSoup(html, "html.parser").find_all("time", attrs={"datetime": True}):
        try:
            values.append(datetime.fromisoformat(tag["datetime"].strip().replace("Z", "+00:00")).date())
        except ValueError:
            pass
    return max(values).isoformat() if values else None


def find_write_for_us(html: str, base_url: str) -> str | None:
    """Find a contribution page link."""
    pattern = re.compile(
        r"write for us|write-for-us|guest post|guest-post|contribute|advertise|sponsored post|publiez|scrivi per noi|escreva para|konuk yaz|bizim için yaz",
        re.I,
    )
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        if pattern.search(a.get_text(" ", strip=True) + " " + a["href"]):
            return urljoin(base_url, a["href"])
    return None


def offtopic_hits(text: str) -> list[str]:
    """Find whole-word off-topic terms."""
    plain = BeautifulSoup(text, "html.parser").get_text(" ")
    return sorted(k for k in set(OFFTOPIC) if re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", plain, re.I))


def outbound_ratio(html: str, base_url: str) -> float | None:
    """Calculate external anchors divided by anchors with href."""
    anchors = BeautifulSoup(html, "html.parser").find_all("a", href=True)
    if not anchors:
        return None
    host = urlparse(base_url).hostname
    external = sum(
        bool(urlparse(a["href"]).hostname and urlparse(a["href"]).hostname != host) for a in anchors
    )
    return external / len(anchors)


def detect_language(html: str) -> str | None:
    """Read the leading language code from html lang."""
    lang = BeautifulSoup(html, "html.parser").html
    value = lang.get("lang", "") if lang else ""
    return value.split("-")[0].lower() or None


def default_fetch(url: str) -> tuple[int, str]:
    """Fetch a URL with timeout, retry, and project user agent."""
    for attempt in range(2):
        try:
            with httpx.Client(timeout=10, headers={"User-Agent": UA}, follow_redirects=True) as client:
                r = client.get(url)
                return r.status_code, r.text
        except httpx.HTTPError:
            if attempt:
                raise
            time.sleep(0.05)
    raise RuntimeError("fetch failed")


def enrich(url: str, fetch: Fetch = default_fetch) -> Signals:
    """Gather candidate page, sitemap, feed, and contribution signals."""
    result = Signals()
    origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    try:
        status, home = fetch(url)
    except Exception as exc:
        result.errors.append(f"homepage: {type(exc).__name__}")
        return result
    if status != 200:
        result.errors.append(f"homepage: HTTP {status}")
        return result
    result.language = detect_language(home)
    result.outbound_ratio = outbound_ratio(home, url)
    wfu = find_write_for_us(home, url)
    dates = []
    failures = []
    home_date = parse_time_tags(home)
    if home_date:
        dates.append(home_date)
    for p in ("/sitemap.xml", "/sitemap_index.xml"):
        try:
            st, body = fetch(origin + p)
            if st == 200:
                d = parse_sitemap_latest(body)
                if d:
                    dates.append(d)
                    break
        except Exception as exc:
            failures.append(type(exc).__name__)
    # Sitemaps are often stale; a blog listing with <time datetime> is a better freshness signal.
    try:
        st, body = fetch(origin + "/blog/")
        if st == 200:
            d = parse_time_tags(body)
            if d:
                dates.append(d)
    except Exception as exc:
        failures.append(type(exc).__name__)
    for p in ("/feed", "/rss.xml"):
        try:
            st, body = fetch(origin + p)
            if st == 200:
                d = parse_rss_latest(body)
                if d:
                    dates.append(d)
                    break
        except Exception:
            failures.append("feed error")
    result.last_post = max(dates) if dates else None
    if not dates and failures:
        result.errors.append("date sources unavailable")
    if wfu:
        result.write_for_us_url = wfu
        try:
            st, body = fetch(wfu)
            if st == 200:
                result.offtopic_hits = offtopic_hits(body)
            else:
                result.errors.append(f"write-for-us: HTTP {st}")
        except Exception as exc:
            result.errors.append(f"write-for-us: {type(exc).__name__}")
    return result

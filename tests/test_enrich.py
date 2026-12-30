from pathlib import Path

from scout.enrich import (
    detect_language,
    enrich,
    find_write_for_us,
    offtopic_hits,
    outbound_ratio,
    parse_rss_latest,
    parse_sitemap_latest,
    parse_time_tags,
)

F = Path(__file__).parent / "fixtures"


def test_parse_time_tags():
    html = (
        '<time datetime="2026-11-24T10:00:00+00:00">Nov 24</time>'
        '<time datetime="2026-10-06">x</time><time>no attr</time>'
    )
    assert parse_time_tags(html) == "2026-11-24"
    assert parse_time_tags("<p>none</p>") is None


def test_enrich_uses_blog_time_tags_when_sitemap_is_stale():
    stale_sitemap = (F / "sitemap.xml").read_text(encoding="utf-8").replace(
        "2026-11-20T08:00:00+00:00", "2026-05-05"
    )
    pages = {
        "https://b.example": "<html lang='en'><a href='/blog/'>Blog</a></html>",
        "https://b.example/sitemap.xml": stale_sitemap,
        "https://b.example/blog/": '<time datetime="2026-11-24">Nov 24</time>',
    }

    def fetch(u):
        return (200, pages[u]) if u in pages else (404, "")

    assert enrich("https://b.example", fetch).last_post == "2026-11-24"


def read(n):
    return (F / n).read_text(encoding="utf-8")


def test_sitemap():
    assert parse_sitemap_latest(read("sitemap.xml")) == "2026-11-20"


def test_rss():
    assert parse_rss_latest(read("rss.xml")) == "2026-12-01"


def test_wfu():
    assert find_write_for_us(read("home.html"), "https://one.example") == "https://one.example/write-for-us"


def test_offtopic():
    assert offtopic_hits(read("wfu_spammy.html")) == ["betting", "casino", "cbd"]


def test_outbound():
    assert outbound_ratio(read("home.html"), "https://one.example") == 0.25


def test_lang():
    assert detect_language(read("home.html")) == "en"


def test_enrich_fake_fetch():
    pages = {
        "https://one.example": read("home.html"),
        "https://one.example/sitemap.xml": read("sitemap.xml"),
        "https://one.example/feed": read("rss.xml"),
        "https://one.example/write-for-us": read("wfu_spammy.html"),
    }
    s = enrich("https://one.example", lambda u: (200, pages[u]) if u in pages else (404, ""))
    assert (
        s.last_post == "2026-12-01"
        and s.offtopic_hits == ["betting", "casino", "cbd"]
        and s.language == "en"
        and not s.errors
    )


def test_network_error():
    s = enrich("https://down.example", lambda u: (_ for _ in ()).throw(TimeoutError("t")))
    assert s.last_post is None and s.errors

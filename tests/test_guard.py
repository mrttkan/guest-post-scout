from scout.guard import guard_article, similarity

SRC = "A certificate is mandatory for all goods on this route and the document must be validated by the carrier before loading starts"


def test_clean():
    assert guard_article("See https://example.com/en/guide", [SRC], ["rivalname"]).ok


def test_bad_link_and_term():
    r = guard_article("Visit https://other.example and RivalName", [], ["rivalname"])
    assert (
        not r.ok
        and any("non-target" in p for p in r.problems)
        and any("banned term" in p for p in r.problems)
    )


def test_copy():
    assert guard_article(SRC, [SRC], []).max_similarity > 0.9


def test_empty_similarity():
    assert similarity("", "a b c d e") == 0


def test_reject_subdomain():
    assert not guard_article("https://sub.example.com/x", [], []).ok


def test_custom_target_host():
    assert guard_article("https://www.client.example/x", [], [], target_host="client.example").ok
    assert not guard_article("https://example.com/x", [], [], target_host="client.example").ok

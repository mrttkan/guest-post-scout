from scout.monitor import check_link, monitor_urls


def test_found_with_rel():
    assert check_link('<a href="https://example.com/en/guide" rel="sponsored noopener">x</a>') == (
        True,
        "https://example.com/en/guide",
        "sponsored noopener",
    )


def test_missing():
    assert check_link('<a href="https://x.example">x</a>') == (False, None, None)


def test_error():
    assert monitor_urls(["https://p.example/post"], lambda u: (_ for _ in ()).throw(TimeoutError("t")))[
        0
    ].error

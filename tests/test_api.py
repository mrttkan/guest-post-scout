import json

from fastapi.testclient import TestClient

from api.app import create_app

TOK = "t" * 43
AUTH = {"Authorization": f"Bearer {TOK}"}


def client(tmp_path, limit=60):
    (tmp_path / "scored.json").write_text(
        json.dumps({"generated": "2026-12-03", "scored": [], "shortlist": [], "total_usd": 0})
    )
    return TestClient(create_app(tmp_path, TOK, rate_limit=limit))


def test_health(tmp_path):
    assert client(tmp_path).get("/healthz").json() == {"ok": True}


def test_report_requires_bearer(tmp_path):
    c = client(tmp_path)
    assert c.get("/api/report").status_code == 401
    assert c.get("/api/report", headers={"Authorization": "Bearer wrong"}).status_code == 401
    r = c.get("/api/report", headers=AUTH)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"


def test_token_routes_in_path_do_not_exist(tmp_path):
    c = client(tmp_path)
    assert c.get(f"/report/{TOK}").status_code == 404
    assert c.get(f"/api/report/{TOK}").status_code == 404


def test_report_page_is_public_shell(tmp_path):
    r = client(tmp_path).get("/")
    assert r.status_code == 200 and "location.hash" in r.text and r.headers["cache-control"] == "no-store"


def test_legacy_report_route_redirects_to_root(tmp_path):
    r = client(tmp_path).get("/r", follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"] == "/"


def test_report_page_has_strict_csp(tmp_path):
    csp = client(tmp_path).get("/").headers["content-security-policy"]
    for part in ("default-src 'none'", "connect-src 'self'", "font-src 'self'", "frame-ancestors 'none'"):
        assert part in csp
    assert "http" not in csp  # no third-party origins


def test_assets_serve_only_whitelisted_fonts(tmp_path):
    c = client(tmp_path)
    r = c.get("/assets/archivo-latin.woff2")
    assert r.status_code == 200 and r.headers["content-type"] == "font/woff2"
    assert "immutable" in r.headers["cache-control"]
    for bad in ("report.html", "..%2Fapp.py", "x.woff2"):
        assert c.get(f"/assets/{bad}").status_code == 404


def test_headers(tmp_path):
    r = client(tmp_path).get("/healthz")
    assert r.headers["x-robots-tag"] == "noindex" and r.headers["referrer-policy"] == "no-referrer"


def test_rate_limit(tmp_path):
    c = client(tmp_path, 3)
    for _ in range(3):
        assert c.get("/healthz").status_code == 200
    assert c.get("/healthz").status_code == 429


def test_rate_limit_uses_last_forwarded_hop(tmp_path):
    c = client(tmp_path, 2)
    h = {"X-Forwarded-For": "1.1.1.1, 9.9.9.9"}
    assert c.get("/healthz", headers=h).status_code == 200
    assert c.get("/healthz", headers={"X-Forwarded-For": "2.2.2.2, 9.9.9.9"}).status_code == 200
    # spoofing the first hop does not create a fresh bucket: same real peer 9.9.9.9
    assert c.get("/healthz", headers={"X-Forwarded-For": "3.3.3.3, 9.9.9.9"}).status_code == 429


def test_docs_require_bearer_and_return_markdown(tmp_path):
    c = client(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "note.md").write_text("# Note\nhello", encoding="utf-8")
    (docs / "secret.txt").write_text("nope", encoding="utf-8")
    assert c.get("/api/docs").status_code == 401
    r = c.get("/api/docs", headers=AUTH)
    assert r.status_code == 200 and r.json() == {"note": "# Note\nhello"}
    assert r.headers["cache-control"] == "no-store"


def test_files_require_bearer_and_block_traversal(tmp_path):
    c = client(tmp_path)
    files = tmp_path / "files"
    files.mkdir()
    (files / "scores.xlsx").write_bytes(b"PK\x03\x04data")
    (tmp_path / "secret.pdf").write_bytes(b"%PDF secret")
    assert c.get("/api/files/scores.xlsx").status_code == 401
    r = c.get("/api/files/scores.xlsx", headers=AUTH)
    assert r.status_code == 200 and r.content.startswith(b"PK")
    assert "attachment" in r.headers["content-disposition"]
    assert c.get("/api/files", headers=AUTH).json() == [{"name": "scores.xlsx", "bytes": 8}]
    for bad in ("..%2Fsecret.pdf", "%2E%2E%2Fsecret.pdf", "missing.pdf", "note.exe"):
        assert c.get(f"/api/files/{bad}", headers=AUTH).status_code == 404


def test_shots_require_bearer_inline_png_and_block_traversal(tmp_path):
    c = client(tmp_path)
    shots = tmp_path / "shots"
    shots.mkdir()
    (shots / "lad.png").write_bytes(b"\x89PNGdata")
    (shots / "notes.txt").write_text("x")
    (tmp_path / "secret.png").write_bytes(b"\x89PNGsecret")
    assert c.get("/api/shots").status_code == 401
    assert c.get("/api/shots/lad.png").status_code == 401
    assert c.get("/api/shots", headers=AUTH).json() == ["lad.png"]
    r = c.get("/api/shots/lad.png", headers=AUTH)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert "attachment" not in r.headers.get("content-disposition", "")
    for bad in ("..%2Fsecret.png", "notes.txt", "missing.png", "LAD.PNG"):
        assert c.get(f"/api/shots/{bad}", headers=AUTH).status_code == 404


def test_report_csp_allows_blob_images(tmp_path):
    assert "img-src 'self' data: blob:" in client(tmp_path).get("/").headers["content-security-policy"]


def test_report_refreshes_on_token_hash_and_bfcache_restore(tmp_path):
    page = client(tmp_path).get("/").text
    assert 'addEventListener("hashchange"' in page
    assert 'addEventListener("pageshow"' in page


def test_report_loads_outreach_each_time(tmp_path):
    c = client(tmp_path)
    (tmp_path / "outreach.json").write_text(
        json.dumps([{"candidate_id": "a", "status": "confirmed", "confirmed_price_usd": 25}])
    )
    assert c.get("/api/report", headers=AUTH).json()["confirmed_total_usd"] == 25

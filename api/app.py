"""Read-only report service for Guest Post Scout.

The access token never travels in a URL path or query string: the report page is a static
shell served at ``/`` and reads the token from the URL fragment (``/#<token>``), which
browsers never send to the server. The page then calls ``/api/report`` with an
``Authorization: Bearer <token>`` header. This keeps the token out of proxy access logs and
Referer headers.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

STATIC_DIR = Path(__file__).parent / "static"
# Fonts are self-hosted so the page never calls a third party (no viewer IP leaks to a font CDN).
ASSETS = {"archivo-latin.woff2": "font/woff2", "archivo-latin-ext.woff2": "font/woff2"}
# The page has one inline <style> and one inline <script>; everything else must come from this origin.
REPORT_CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src 'self'; "
    "connect-src 'self'; img-src 'self' data: blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
MEDIA = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
}
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.(pdf|xlsx|csv)")
# Evidence screenshots (outreach sent, replies): lowercase id + .png, shown inline on the page.
SHOT_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}\.png")


def client_ip(request: Request) -> str:
    """Return the client IP as seen by the trusted reverse proxy.

    Caddy appends the real peer address to X-Forwarded-For, so the last entry is the one we
    can trust; earlier entries are client-controlled.
    """
    forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if forwarded:
        return forwarded[-1]
    return request.client.host if request.client else "unknown"


def create_app(data_dir: str | Path, token: str, rate_limit: int = 60) -> FastAPI:
    """Build the read-only report app over a (bind-mounted) data directory."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    data_path = Path(data_dir)
    hits: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def headers_and_limit(request: Request, call_next):
        now = time.monotonic()
        ip = client_ip(request)
        bucket = hits[ip]
        while bucket and bucket[0] <= now - 60:
            bucket.popleft()
        if len(bucket) >= rate_limit:
            response = JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
        else:
            bucket.append(now)
            response = await call_next(request)
        if not bucket:
            hits.pop(ip, None)
        response.headers["X-Robots-Tag"] = "noindex"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path in {"/", "/r"} or request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    docs_dir = data_path / "docs"
    files_dir = data_path / "files"
    shots_dir = data_path / "shots"

    def safe_file(name: str) -> Path | None:
        """Return a file inside files/ only for plain names with an allowed extension."""
        if not SAFE_NAME.fullmatch(name):
            return None
        path = (files_dir / name).resolve()
        if path.parent != files_dir.resolve() or not path.is_file():
            return None
        return path

    def report_data() -> dict[str, Any]:
        scored = json.loads((data_path / "scored.json").read_text(encoding="utf-8"))
        outreach_path = data_path / "outreach.json"
        outreach = json.loads(outreach_path.read_text(encoding="utf-8")) if outreach_path.exists() else []
        confirmed = [r for r in outreach if r.get("status") == "confirmed"]
        return {
            "generated": scored.get("generated"),
            "scored": scored.get("scored", []),
            "shortlist": scored.get("shortlist", []),
            "contacted": scored.get("contacted", []),
            "budget_usd": scored.get("budget_usd", 200),
            "total_usd": scored.get("total_usd", 0),
            "outreach": outreach,
            "confirmed": confirmed,
            "confirmed_total_usd": sum(r.get("confirmed_price_usd") or 0 for r in confirmed),
        }

    def authorized(request: Request) -> bool:
        header = request.headers.get("authorization", "")
        scheme, _, value = header.partition(" ")
        return scheme.lower() == "bearer" and hmac.compare_digest(value.encode(), token.encode())

    @app.get("/healthz")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/")
    async def report_page() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "report.html",
            media_type="text/html",
            headers={"Content-Security-Policy": REPORT_CSP},
        )

    @app.get("/r")
    async def legacy_report_page() -> RedirectResponse:
        return RedirectResponse(url="/", status_code=308)

    @app.get("/assets/{name}")
    async def asset(name: str):
        """Serve only the whitelisted font files; nothing else in static/ is reachable here."""
        if name not in ASSETS:
            return JSONResponse({"detail": "not found"}, status_code=404)
        return FileResponse(
            STATIC_DIR / name,
            media_type=ASSETS[name],
            headers={"Cache-Control": "public, max-age=31536000, immutable"},
        )

    @app.get("/api/report")
    async def api_report(request: Request):
        if not authorized(request):
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        return report_data()

    @app.get("/api/docs")
    async def api_docs(request: Request):
        """Markdown documents shown as tabs (note, outlines, how it works)."""
        if not authorized(request):
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        if not docs_dir.is_dir():
            return {}
        return {p.stem: p.read_text(encoding="utf-8") for p in sorted(docs_dir.glob("*.md"))}

    @app.get("/api/files")
    async def api_files(request: Request):
        if not authorized(request):
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        if not files_dir.is_dir():
            return []
        return [
            {"name": p.name, "bytes": p.stat().st_size}
            for p in sorted(files_dir.iterdir())
            if p.is_file() and SAFE_NAME.fullmatch(p.name)
        ]

    @app.get("/api/files/{name}")
    async def api_file(name: str, request: Request):
        if not authorized(request):
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        path = safe_file(name)
        if path is None:
            return JSONResponse({"detail": "not found"}, status_code=404)
        return FileResponse(path, media_type=MEDIA[path.suffix.lower()], filename=path.name)

    @app.get("/api/shots")
    async def api_shots(request: Request):
        """Names of evidence screenshots (personal details are redacted before upload)."""
        if not authorized(request):
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        if not shots_dir.is_dir():
            return []
        return [p.name for p in sorted(shots_dir.iterdir()) if p.is_file() and SHOT_NAME.fullmatch(p.name)]

    @app.get("/api/shots/{name}")
    async def api_shot(name: str, request: Request):
        if not authorized(request):
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        if not SHOT_NAME.fullmatch(name):
            return JSONResponse({"detail": "not found"}, status_code=404)
        path = (shots_dir / name).resolve()
        if path.parent != shots_dir.resolve() or not path.is_file():
            return JSONResponse({"detail": "not found"}, status_code=404)
        return FileResponse(path, media_type="image/png")

    return app


if os.environ.get("SCOUT_TOKEN"):
    app = create_app(os.environ.get("SCOUT_DATA", "/app/data"), os.environ["SCOUT_TOKEN"])

"""One-command demo: fictional data in, scored report out."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
TOKEN = "demo"


def build_demo(out: Path, run: Callable[[list[str]], int]) -> None:
    """Score and export the example data into ``out``, laid out like a real data directory."""
    if not EXAMPLES.is_dir():
        raise SystemExit("The demo needs the examples/ folder: run it from a clone of the repository.")
    (out / "files").mkdir(parents=True, exist_ok=True)
    (out / "docs").mkdir(exist_ok=True)
    args = ["score", "--today", "2026-12-15", "--contacted", "harbor,trade,packer,lena"]
    for name, suffix in (("candidates", "csv"), ("signals", "json"), ("labels", "json")):
        args += [f"--{name}", str(EXAMPLES / f"{name}.{suffix}")]
    run([*args, "--out", str(out / "scored.json")])
    run(["export", "--scored", str(out / "scored.json"), "--out", str(out / "files" / "Guest_Post_Scores.xlsx")])
    shutil.copy(EXAMPLES / "outreach.json", out / "outreach.json")
    for doc in (EXAMPLES / "docs").glob("*.md"):
        shutil.copy(doc, out / "docs" / doc.name)


def serve_demo(out: Path, port: int) -> None:
    """Serve the demo report on localhost only."""
    import uvicorn

    os.environ.pop("SCOUT_TOKEN", None)
    from api.app import create_app

    print(f"Demo report: http://127.0.0.1:{port}/#{TOKEN}", flush=True)
    uvicorn.run(create_app(out, TOKEN), host="127.0.0.1", port=port, log_level="warning")

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from pathlib import Path

from scout.enrich import enrich
from scout.export import write_xlsx
from scout.guard import guard_article
from scout.models import (
    labels_from_json,
    load_candidates_csv,
    load_json,
    save_json,
    scored_from_json,
    signals_from_json,
)
from scout.monitor import monitor_urls
from scout.demo import build_demo, serve_demo
from scout.score import DEFAULT_ACCEPT, DEFAULT_BUDGET, final_shortlist, load_weights, score_all


def positive(value: str) -> float:
    """Parse a budget greater than zero."""
    number = float(value)
    if not 0 < number < float("inf"):
        raise argparse.ArgumentTypeError("must be greater than 0")
    return number


def main(argv: list[str] | None = None) -> int:
    """Run the scout command line interface."""
    p = argparse.ArgumentParser(prog="scout")
    subs = p.add_subparsers(dest="command", required=True)
    e = subs.add_parser("enrich")
    e.add_argument("--candidates", required=True)
    e.add_argument("--out", required=True)
    s = subs.add_parser("score")
    s.add_argument("--candidates", required=True)
    s.add_argument("--signals", required=True)
    s.add_argument("--labels", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--today")
    s.add_argument(
        "--contacted",
        default="",
        help="comma-separated ids that received offer requests (shown as the pending shortlist until prices arrive)",
    )
    s.add_argument("--budget", type=positive, default=DEFAULT_BUDGET, help="total budget in USD (default: 200)")
    s.add_argument(
        "--accept",
        default=",".join(DEFAULT_ACCEPT),
        help="comma-separated payment methods you can use; sites offering none of them are rejected",
    )
    x = subs.add_parser("export")
    x.add_argument("--scored", required=True)
    x.add_argument("--out", required=True)
    g = subs.add_parser("guard")
    g.add_argument("--article", required=True)
    g.add_argument("--source-dir", required=True)
    g.add_argument("--ban", action="append", default=[])
    g.add_argument("--target", default="example.com", help="the only host that articles may link to")
    m = subs.add_parser("monitor")
    m.add_argument("--pages", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--target", default="example.com", help="host whose link must be present")
    d = subs.add_parser("demo", help="build a report from the fictional example data and serve it locally")
    d.add_argument("--out", default="out/demo")
    d.add_argument("--port", type=int, default=8000)
    d.add_argument("--build-only", action="store_true")
    a = p.parse_args(argv)
    if a.command == "demo":
        build_demo(Path(a.out), main)
        if not a.build_only:
            serve_demo(Path(a.out), a.port)
    elif a.command == "enrich":
        rows = [c for c in load_candidates_csv(a.candidates) if c.channel != "linkedin"]
        save_json(a.out, {c.id: enrich(c.url) for c in rows})
    elif a.command == "score":
        cs = load_candidates_csv(a.candidates)
        ss = signals_from_json(load_json(a.signals))
        ls = labels_from_json(load_json(a.labels))
        today = date.fromisoformat(a.today) if a.today else date.today()
        accept = tuple(x.strip().lower() for x in a.accept.split(",") if x.strip())
        rows = score_all(cs, ss, ls, load_weights(), today, a.budget, accept)
        short = final_shortlist(rows, a.budget)
        save_json(
            a.out,
            {
                "generated": datetime.now(timezone.utc).isoformat(),
                "scored": rows,
                "shortlist": [r.candidate.id for r in short],
                "contacted": [x.strip() for x in a.contacted.split(",") if x.strip()],
                "budget_usd": a.budget,
                "accept": list(accept),
                "total_usd": sum(r.candidate.price_usd or 0 for r in short),
            },
        )
    elif a.command == "export":
        data = load_json(a.scored)
        rows, ids = scored_from_json(data)
        pending = not ids
        if pending:
            ids = data.get("contacted", [])
        w = load_weights()
        budget = data.get("budget_usd", DEFAULT_BUDGET)
        accept = "/".join(data.get("accept", DEFAULT_ACCEPT))
        method = [
            "Weights: " + ", ".join(f"{k} {v:g}" for k, v in w.items()) + " (spam is inverse: lower risk scores higher).",
            "The *_part columns show each criterion on a 0-1 scale; score = 100 x the weighted sum (before penalties).",
            f"Hard rejects: off-topic 'write for us' (3+ hits), payment not {accept}, LinkedIn < 200.",
            (
                "Reviewer rejects: candidates I excluded after checking them by hand keep their score for context, "
                "are shaded, and carry the reason in the reject_reason column."
            ),
            "Penalties: last post older than 180 days x0.8; traffic trending down -0.3 on the spam part.",
            "Unknown traffic/price/payment are marked 'unknown' and lower confidence; the AI never estimates them.",
            f"Shortlist rule: highest scores first while the total price stays within USD {budget:g} (3-10 placements).",
        ]
        if pending:
            method.append(
                "Prices are not confirmed yet: the Shortlist sheet lists the placements that received offer "
                "requests; the budget check runs again when written prices arrive."
            )
        write_xlsx(a.out, rows, [r for r in rows if r.candidate.id in ids], method)
    elif a.command == "guard":
        text = Path(a.article).read_text(encoding="utf-8")
        sources = [f.read_text(encoding="utf-8") for f in Path(a.source_dir).glob("*") if f.is_file()]
        result = guard_article(text, sources, a.ban, target_host=a.target)
        for problem in result.problems:
            print(problem)
        return 0 if result.ok else 1
    else:
        pages = [x.strip() for x in Path(a.pages).read_text(encoding="utf-8").splitlines() if x.strip()]
        save_json(
            a.out,
            monitor_urls(
                pages, lambda u: __import__("scout.enrich", fromlist=["default_fetch"]).default_fetch(u), a.target
            ),
        )
    return 0

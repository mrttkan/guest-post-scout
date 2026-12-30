from __future__ import annotations

from datetime import date
from math import log10
from pathlib import Path

import yaml

from scout.models import Candidate, Labels, ScoredCandidate, Signals

DEFAULT_BUDGET = 200.0
DEFAULT_ACCEPT = ("card", "crypto", "binance")


def load_weights(path: str | None = None) -> dict[str, float]:
    """Load scoring weights."""
    p = Path(path) if path else Path(__file__).with_name("weights.yaml")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def score_candidate(
    c: Candidate,
    s: Signals,
    l: Labels | None,
    w: dict[str, float],
    today: date,
    budget: float = DEFAULT_BUDGET,
    accept: tuple[str, ...] = DEFAULT_ACCEPT,
) -> ScoredCandidate:
    """Score and flag one candidate."""
    flags = []
    topic = l.topic_fit / 5 if l else 0.3
    if l is None:
        flags.append("needs_review")
    if c.channel == "linkedin":
        traffic = min(1, (c.linkedin_connections or 0) / 2000)
    elif c.monthly_visits is None:
        traffic = 0.3
        flags.append("traffic_unknown")
    else:
        traffic = min(1, log10(max(c.monthly_visits, 1)) / 6)
    if c.traffic_trend == "down":
        flags.append("traffic_drop")
    spam = 1 - max(l.spam_suspicion / 5 if l else 0, min(1, len(s.offtopic_hits) / 3))
    if c.traffic_trend == "down":
        spam = max(0, spam - 0.3)
    price = 0.3 if c.price_usd is None else max(0, 1 - c.price_usd / budget)
    if c.price_usd is None:
        flags.append("price_unknown")
    link = {"dofollow": 1, "sponsored": 0.7, "nofollow": 0.5}.get(c.link_type, 0.3)
    permanence = {"permanent": 1, "12m": 0.6, "temporary": 0.1}.get(c.permanence, 0.3)
    parts = {
        "topic": topic,
        "traffic": traffic,
        "spam": spam,
        "price": price,
        "link": link,
        "permanence": permanence,
    }
    score = round(100 * sum(w[k] * parts[k] for k in w), 1)
    if c.channel == "site" and s.last_post:
        try:
            if (today - date.fromisoformat(s.last_post)).days > 180:
                flags.append("stale")
                score = round(score * 0.8, 1)
        except ValueError:
            pass
    reason = None
    if len(s.offtopic_hits) >= 3:
        reason = "sells_any_topic"
    elif c.payment_methods and set(c.payment_methods).isdisjoint(accept):
        reason = "payment_incompatible"
    elif c.channel == "linkedin" and (c.linkedin_connections is None or c.linkedin_connections < 200):
        reason = "linkedin_under_200"
    if c.payment_methods == []:
        flags.append("payment_unknown")
    if reason:
        flags.extend(["rejected", reason])
        score = 0
    elif c.reject_reason:
        flags.extend(["rejected", "reviewer_reject"])
    unknown = sum(
        f in {"needs_review", "traffic_unknown", "price_unknown", "payment_unknown"} for f in flags
    ) + bool(s.errors)
    confidence = "high" if unknown == 0 else "medium" if unknown <= 2 else "low"
    return ScoredCandidate(c, s, l, score, parts, flags, confidence)


def score_all(
    cands,
    signals: dict[str, Signals],
    labels: dict[str, Labels],
    w,
    today: date,
    budget: float = DEFAULT_BUDGET,
    accept: tuple[str, ...] = DEFAULT_ACCEPT,
) -> list[ScoredCandidate]:
    """Score candidates sorted by score then stable id."""
    return sorted(
        (
            score_candidate(c, signals.get(c.id, Signals()), labels.get(c.id), w, today, budget, accept)
            for c in cands
        ),
        key=lambda x: (-x.score, x.candidate.id),
    )


def choose_shortlist(
    scored: list[ScoredCandidate], budget: float = DEFAULT_BUDGET, min_n: int = 3, max_n: int = 10
) -> list[ScoredCandidate]:
    """Greedily select highest scores within budget."""
    result = []
    total = 0.0
    for row in sorted(scored, key=lambda x: (-x.score, x.candidate.id)):
        price = row.candidate.price_usd
        if "rejected" in row.flags or price is None:
            continue
        if total + price <= budget:
            result.append(row)
            total += price
        if len(result) >= max_n:
            break
    return result


def final_shortlist(scored: list[ScoredCandidate], budget: float = DEFAULT_BUDGET, min_n: int = 3) -> list[ScoredCandidate]:
    """The shortlist needs 3-10 sites: until at least ``min_n`` priced sites fit the budget, the shortlist stays pending ([])."""
    short = choose_shortlist(scored, budget=budget, min_n=min_n)
    return short if len(short) >= min_n else []

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any


@dataclass
class Candidate:
    id: str
    name: str
    url: str
    channel: str
    language: str
    audience_side: str
    monthly_visits: int | None
    traffic_source: str
    traffic_checked: str
    traffic_trend: str
    price_usd: float | None
    payment_methods: list[str]
    link_type: str
    permanence: str
    contact: str
    notes: str = ""
    linkedin_connections: int | None = None
    # Set after a human review (e.g. "only sold through a broker"); keeps the score for context
    # but removes the candidate from the shortlist.
    reject_reason: str = ""


@dataclass
class Signals:
    last_post: str | None = None
    write_for_us_url: str | None = None
    offtopic_hits: list[str] = field(default_factory=list)
    outbound_ratio: float | None = None
    language: str | None = None
    errors: list[str] = field(default_factory=list)


@dataclass
class Labels:
    topic_fit: int
    topic_reason: str
    spam_suspicion: int
    spam_reason: str


@dataclass
class ScoredCandidate:
    candidate: Candidate
    signals: Signals
    labels: Labels | None
    score: float
    parts: dict[str, float]
    flags: list[str]
    confidence: str


@dataclass
class OutreachRecord:
    candidate_id: str
    channel: str
    sent_at: str | None
    status: str
    confirmed_price_usd: float | None = None
    payment_methods: list[str] = field(default_factory=list)
    turnaround: str = ""
    link_type: str = "unknown"
    sponsored_label: str = "unknown"
    permanence: str = "unknown"
    content_rules: str = ""
    evidence: str = ""
    replied_at: str | None = None
    payment_terms: str = ""


def load_candidates_csv(path: str | Path) -> list[Candidate]:
    """Load candidate rows, parsing optional numeric cells."""
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        return [
            Candidate(
                id=r["id"],
                name=r["name"],
                url=r["url"],
                channel=r["channel"],
                language=r["language"],
                audience_side=r["audience_side"],
                monthly_visits=_int(r.get("monthly_visits")),
                traffic_source=r.get("traffic_source", ""),
                traffic_checked=r.get("traffic_checked", ""),
                traffic_trend=r.get("traffic_trend", "unknown") or "unknown",
                price_usd=_float(r.get("price_usd")),
                payment_methods=[
                    x.strip().lower() for x in r.get("payment_methods", "").split(";") if x.strip()
                ],
                link_type=r.get("link_type", "unknown"),
                permanence=r.get("permanence", "unknown"),
                contact=r.get("contact", ""),
                notes=r.get("notes", ""),
                linkedin_connections=_int(r.get("linkedin_connections")),
                reject_reason=(r.get("reject_reason") or "").strip(),
            )
            for r in rows
        ]


def _int(value: str | None) -> int | None:
    return int(value) if value and value.strip() else None


def _float(value: str | None) -> float | None:
    return float(value) if value and value.strip() else None


def to_jsonable(obj: Any) -> Any:
    """Convert dataclasses and nested containers into JSON values."""
    if is_dataclass(obj):
        return to_jsonable(asdict(obj))
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    return obj


def save_json(path: str | Path, obj: Any) -> None:
    """Write JSON data as UTF-8."""
    Path(path).write_text(json.dumps(to_jsonable(obj), ensure_ascii=False, indent=2), encoding="utf-8")


def load_json(path: str | Path) -> Any:
    """Read JSON data."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def labels_from_json(data: dict[str, dict[str, Any]]) -> dict[str, Labels]:
    """Validate label rows and build typed labels."""
    result = {}
    for key, row in data.items():
        try:
            topic, spam = row["topic_fit"], row["spam_suspicion"]
            if type(topic) is not int or type(spam) is not int or not 0 <= topic <= 5 or not 0 <= spam <= 5:
                raise ValueError
            result[key] = Labels(topic, str(row["topic_reason"]), spam, str(row["spam_reason"]))
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"bad labels for {key}") from None
    return result


def signals_from_json(data: dict[str, dict[str, Any]]) -> dict[str, Signals]:
    """Build signals indexed by candidate id."""
    return {key: Signals(**value) for key, value in data.items()}


def outreach_from_json(data: list[dict[str, Any]]) -> list[OutreachRecord]:
    """Validate outreach statuses and build records."""
    statuses = {"drafted", "sent", "replied", "confirmed", "declined", "no_reply"}
    result = []
    for row in data:
        if row.get("status") not in statuses:
            raise ValueError(f"unknown outreach status: {row.get('status')}")
        result.append(OutreachRecord(**row))
    return result


def scored_from_json(data: dict[str, Any]) -> tuple[list[ScoredCandidate], list[str]]:
    """Deserialize scored report and shortlist ids."""
    scored = []
    for row in data.get("scored", []):
        c = Candidate(**row["candidate"])
        s = Signals(**row.get("signals", {}))
        l = Labels(**row["labels"]) if row.get("labels") else None
        scored.append(
            ScoredCandidate(
                c, s, l, row["score"], row.get("parts", {}), row.get("flags", []), row["confidence"]
            )
        )
    return scored, list(data.get("shortlist", []))

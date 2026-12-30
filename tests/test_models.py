import pytest

from scout.models import (
    Labels,
    labels_from_json,
    load_candidates_csv,
    outreach_from_json,
    to_jsonable,
)

CSV = """id,name,url,channel,language,audience_side,monthly_visits,traffic_source,traffic_checked,traffic_trend,price_usd,payment_methods,link_type,permanence,contact,notes,linkedin_connections
s1,Site One,https://one.example,site,en,origin,12000,Similarweb,2026-12-03,up,80,card;crypto,dofollow,permanent,ed@one.example,,
l1,Jane Doe,https://www.linkedin.com/in/jane,linkedin,en,origin,,,,unknown,40,binance,unknown,unknown,linkedin,,850
"""


def test_load_csv(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text(CSV, encoding="utf-8-sig")
    c = load_candidates_csv(p)
    assert c[0].monthly_visits == 12000 and c[0].payment_methods == ["card", "crypto"]
    assert c[0].traffic_trend == "up" and c[1].monthly_visits is None and c[1].linkedin_connections == 850
    assert c[0].price_usd == 80.0


def test_labels_schema():
    ok = labels_from_json(
        {"s1": {"topic_fit": 4, "topic_reason": "x", "spam_suspicion": 1, "spam_reason": "y"}}
    )
    assert ok["s1"] == Labels(4, "x", 1, "y")
    with pytest.raises(ValueError):
        labels_from_json(
            {"s1": {"topic_fit": 9, "topic_reason": "x", "spam_suspicion": 1, "spam_reason": "y"}}
        )


def test_outreach_validation():
    assert (
        outreach_from_json(
            [{"candidate_id": "s1", "channel": "email", "sent_at": None, "status": "drafted"}]
        )[0].status
        == "drafted"
    )
    with pytest.raises(ValueError):
        outreach_from_json([{"candidate_id": "s1", "channel": "email", "sent_at": None, "status": "mystery"}])


def test_outreach_reply_terms():
    r = outreach_from_json([{"candidate_id": "s1", "channel": "email", "sent_at": "2026-12-03 16:40", "status": "replied",
                             "replied_at": "2026-12-04 10:13", "confirmed_price_usd": 100, "payment_terms": "before publication"}])[0]
    assert r.replied_at == "2026-12-04 10:13" and r.payment_terms == "before publication" and r.confirmed_price_usd == 100


def test_to_jsonable_roundtrip():
    assert to_jsonable(Labels(1, "a", 2, "b"))["topic_fit"] == 1

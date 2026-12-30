from datetime import date

from scout.models import Candidate, Labels, Signals
from scout.score import choose_shortlist, final_shortlist, load_weights, score_all, score_candidate

W = load_weights()
T = date(2026, 12, 3)
L = Labels(5, "fit", 0, "clean")


def cand(**kw):
    b = dict(
        id="s1",
        name="S",
        url="https://s.example",
        channel="site",
        language="en",
        audience_side="origin",
        monthly_visits=100000,
        traffic_source="Similarweb",
        traffic_checked="2026-12-03",
        traffic_trend="flat",
        price_usd=50.0,
        payment_methods=["card"],
        link_type="dofollow",
        permanence="permanent",
        contact="e",
    )
    b.update(kw)
    return Candidate(**b)


def test_weights_sum():
    assert abs(sum(W.values()) - 1) < 1e-9


def test_good_site():
    assert score_candidate(cand(), Signals(last_post="2026-11-30"), L, W, T).score > 80


def test_reject_offtopic():
    r = score_candidate(cand(), Signals(offtopic_hits=["casino", "cbd", "betting"]), L, W, T)
    assert r.score == 0 and {"rejected", "sells_any_topic"} <= set(r.flags)


def test_incompatible_payment():
    assert score_candidate(cand(payment_methods=["paypal"]), Signals(), L, W, T).score == 0


def test_linkedin_minimum():
    assert (
        "linkedin_under_200"
        in score_candidate(
            cand(channel="linkedin", linkedin_connections=150, monthly_visits=None), Signals(), L, W, T
        ).flags
    )


def test_stale_penalty():
    f = score_candidate(cand(), Signals(last_post="2026-11-30"), L, W, T).score
    s = score_candidate(cand(), Signals(last_post="2025-01-01"), L, W, T).score
    assert abs(s - round(f * 0.8, 1)) <= 0.2


def test_unknown_confidence():
    assert (
        score_candidate(
            cand(monthly_visits=None, price_usd=None), Signals(errors=["x"]), None, W, T
        ).confidence
        == "low"
    )


def test_shortlist_budget():
    rows = score_all([cand(id=f"s{i}", price_usd=p) for i, p in enumerate([120, 60, 50, 40])], {}, {}, W, T)
    assert sum(x.candidate.price_usd for x in choose_shortlist(rows)) <= 200


def test_exact_budget_allowed():
    rows = score_all([cand(id="a", price_usd=120), cand(id="b", price_usd=80)], {}, {"a": L, "b": L}, W, T)
    assert sum(x.candidate.price_usd for x in choose_shortlist(rows)) == 200


def test_tie_order_id():
    rows = score_all([cand(id="z"), cand(id="a")], {}, {"z": L, "a": L}, W, T)
    assert [x.candidate.id for x in rows] == ["a", "z"]


def test_payment_unknown_flag():
    assert "payment_unknown" in score_candidate(cand(payment_methods=[]), Signals(), L, W, T).flags


def test_payment_unknown_reduces_confidence():
    assert score_candidate(cand(payment_methods=[]), Signals(), L, W, T).confidence == "medium"


def test_traffic_drop_penalty():
    flat = score_candidate(cand(traffic_trend="flat"), Signals(), L, W, T)
    down = score_candidate(cand(traffic_trend="down"), Signals(), L, W, T)
    assert "traffic_drop" in down.flags and down.parts["spam"] == flat.parts["spam"] - 0.3


def test_reviewer_reject_keeps_score_and_is_excluded():
    row = score_candidate(cand(reject_reason="broker only"), Signals(last_post="2026-11-30"), L, W, T)
    assert "rejected" in row.flags and "reviewer_reject" in row.flags
    assert row.score > 80
    assert choose_shortlist([row]) == []


def test_shortlist_is_not_final_below_three_priced_sites():
    rows = score_all([cand(id="a", price_usd=100), cand(id="b", price_usd=None), cand(id="c", price_usd=None)], {}, {}, W, T)
    assert final_shortlist(rows) == []
    assert [r.candidate.id for r in choose_shortlist(rows)] == ["a"]
    three = score_all([cand(id=i, price_usd=50) for i in "abc"], {}, {}, W, T)
    assert len(final_shortlist(three)) == 3


def test_shortlist_allows_up_to_ten():
    rows = [
        score_candidate(cand(id=f"s{i}", price_usd=10.0), Signals(last_post="2026-11-30"), L, W, T)
        for i in range(12)
    ]
    assert len(choose_shortlist(rows)) == 10

from datetime import date

from openpyxl import load_workbook

from scout.export import write_xlsx
from scout.models import Labels, Signals
from scout.score import choose_shortlist, load_weights, score_all
from tests.test_score import cand


def test_xlsx(tmp_path):
    cs = [cand(id="a", price_usd=50), cand(id="b", price_usd=60, payment_methods=["paypal"])]
    sc = score_all(
        cs,
        {"a": Signals(last_post="2026-11-30")},
        {"a": Labels(5, "f", 0, "c"), "b": Labels(5, "f", 0, "c")},
        load_weights(),
        date(2026, 12, 3),
    )
    p = tmp_path / "s.xlsx"
    write_xlsx(p, sc, choose_shortlist(sc), ["weights: topic .30"])
    wb = load_workbook(p)
    assert (
        wb.sheetnames == ["Scores", "Shortlist", "Method"]
        and wb["Scores"]["A1"].value == "id"
        and wb["Scores"].max_row == 3
    )
    assert wb["Shortlist"].cell(wb["Shortlist"].max_row, 1).value == "TOTAL"


def test_xlsx_total_under_price_and_reject_reason_column(tmp_path):
    sc = score_all(
        [cand(id="a", price_usd=50), cand(id="r", reject_reason="off-topic")], {}, {}, load_weights(), date(2026, 12, 3)
    )
    p = tmp_path / "s.xlsx"
    write_xlsx(p, sc, choose_shortlist(sc), [])
    wb = load_workbook(p)
    short = wb["Shortlist"]
    head = [c.value for c in short[1]]
    assert short.cell(short.max_row, head.index("price_usd") + 1).value == 50
    reasons = [r[head.index("reject_reason")] for r in wb["Scores"].iter_rows(min_row=2, values_only=True)]
    assert "off-topic" in reasons


def test_xlsx_shows_each_criterion_score(tmp_path):
    sc = score_all([cand(id="a", price_usd=50)], {}, {"a": Labels(4, "f", 1, "c")}, load_weights(), date(2026, 12, 3))
    p = tmp_path / "s.xlsx"
    write_xlsx(p, sc, [], [])
    ws = load_workbook(p)["Scores"]
    head = [c.value for c in ws[1]]
    row = next(ws.iter_rows(min_row=2, values_only=True))
    for k in ("topic", "traffic", "spam", "price", "link", "permanence"):
        assert f"{k}_part" in head
    assert row[head.index("topic_part")] == 0.8 and row[head.index("price_part")] == 0.75

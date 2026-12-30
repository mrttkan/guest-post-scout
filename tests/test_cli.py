import json

from scout.cli import main


def test_score_export(tmp_path):
    c = tmp_path / "c.csv"
    c.write_text(
        "id,name,url,channel,language,audience_side,monthly_visits,traffic_source,traffic_checked,traffic_trend,price_usd,payment_methods,link_type,permanence,contact,notes,linkedin_connections\na,A,https://a.example,site,en,origin,10000,manual,today,flat,50,card,dofollow,permanent,x,,\nb,B,https://b.example,site,en,origin,10000,manual,today,flat,60,card,dofollow,permanent,x,,\nc,C,https://c.example,site,en,origin,10000,manual,today,flat,40,card,dofollow,permanent,x,,\n"
    )
    sig = tmp_path / "sig.json"
    sig.write_text("{}")
    lab = tmp_path / "lab.json"
    lab.write_text(
        json.dumps(
            {
                x: {"topic_fit": 4, "topic_reason": "fit", "spam_suspicion": 0, "spam_reason": "clean"}
                for x in "abc"
            }
        )
    )
    out = tmp_path / "scored.json"
    xlsx = tmp_path / "out.xlsx"
    assert (
        main(
            [
                "score",
                "--candidates",
                str(c),
                "--signals",
                str(sig),
                "--labels",
                str(lab),
                "--out",
                str(out),
                "--today",
                "2026-12-03",
            ]
        )
        == 0
    )
    assert (
        main(["export", "--scored", str(out), "--out", str(xlsx)]) == 0
        and xlsx.exists()
        and isinstance(json.loads(out.read_text())["shortlist"], list)
    )


def test_contacted_fill_shortlist_sheet_when_prices_unknown(tmp_path):
    from openpyxl import load_workbook

    c = tmp_path / "c.csv"
    header = (
        "id,name,url,channel,language,audience_side,monthly_visits,traffic_source,traffic_checked,"
        "traffic_trend,price_usd,payment_methods,link_type,permanence,contact,notes,linkedin_connections\n"
    )
    rows = "".join(
        f"{x},{x.upper()},https://{x}.example,site,en,origin,,manual,today,unknown,,,unknown,unknown,x,,\n"
        for x in "abc"
    )
    c.write_text(header + rows)
    (tmp_path / "sig.json").write_text("{}")
    (tmp_path / "lab.json").write_text("{}")
    out, xlsx = tmp_path / "scored.json", tmp_path / "out.xlsx"
    args = ["score", "--candidates", str(c), "--signals", str(tmp_path / "sig.json")]
    args += ["--labels", str(tmp_path / "lab.json"), "--out", str(out), "--today", "2026-12-03"]
    assert main(args + ["--contacted", "a,c"]) == 0
    data = json.loads(out.read_text())
    assert data["shortlist"] == [] and data["contacted"] == ["a", "c"]
    assert main(["export", "--scored", str(out), "--out", str(xlsx)]) == 0
    sheet = load_workbook(xlsx)["Shortlist"]
    ids = [sheet.cell(r, 1).value for r in range(2, sheet.max_row + 1)]
    assert "a" in ids and "c" in ids and "b" not in ids


def test_guard_fail(tmp_path):
    article = tmp_path / "a.md"
    article.write_text("https://other.example")
    sources = tmp_path / "sources"
    sources.mkdir()
    assert main(["guard", "--article", str(article), "--source-dir", str(sources)]) == 1


def test_demo_builds_a_full_report(tmp_path):
    out = tmp_path / "demo"
    assert main(["demo", "--out", str(out), "--build-only"]) == 0
    data = json.loads((out / "scored.json").read_text(encoding="utf-8"))
    flags = {r["candidate"]["id"]: r["flags"] for r in data["scored"]}
    assert len(data["shortlist"]) >= 3 and data["total_usd"] <= data["budget_usd"] == 200
    assert "sells_any_topic" in flags["any"] and "payment_incompatible" in flags["wire"]
    assert "reviewer_reject" in flags["shelf"] and "stale" in flags["depot"]
    assert (out / "files" / "Guest_Post_Scores.xlsx").exists()


def test_budget_and_accepted_payments_are_options(tmp_path):
    from scout.demo import EXAMPLES

    out = tmp_path / "scored.json"
    args = ["score", "--today", "2026-12-15", "--out", str(out), "--budget", "500", "--accept", "Bank Transfer"]
    for name in ("candidates.csv", "signals.json", "labels.json"):
        args += ["--" + name.split(".")[0], str(EXAMPLES / name)]
    assert main(args) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    flags = {r["candidate"]["id"]: r["flags"] for r in data["scored"]}
    assert data["budget_usd"] == 500
    assert "payment_incompatible" not in flags["wire"] and "payment_incompatible" in flags["harbor"]

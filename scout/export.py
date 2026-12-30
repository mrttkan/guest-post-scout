from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from scout.models import ScoredCandidate

# Same palette as the report page: ink, paper, signal blue, lane yellow.
INK, PAPER, SIGNAL, LANE, RULE_C = "16191C", "EEF0EB", "1A4DFF", "F2B705", "CDD2CA"
FONT = "Arial"
HEAD_FONT = Font(name=FONT, size=10, bold=True, color=PAPER)
HEAD_FILL = PatternFill("solid", fgColor=INK)
BODY_FONT = Font(name=FONT, size=10, color=INK)
REJECT_FILL = PatternFill("solid", fgColor="F8E7E1")
TOTAL_FILL = PatternFill("solid", fgColor="FCEBB0")
RULE = Border(bottom=Side(style="thin", color=RULE_C))

HEADERS = "id name channel language audience_side url score confidence topic_part traffic_part spam_part price_part link_part permanence_part flags reject_reason topic_fit topic_reason spam_suspicion spam_reason monthly_visits traffic_source traffic_checked traffic_trend price_usd payment_methods link_type permanence last_post write_for_us_url offtopic_hits outbound_ratio contact notes".split()


def _row(x: ScoredCandidate) -> list:
    c, s, l = x.candidate, x.signals, x.labels
    values = {
        "id": c.id,
        "name": c.name,
        "channel": c.channel,
        "language": c.language,
        "audience_side": c.audience_side,
        "url": c.url,
        "score": x.score,
        "confidence": x.confidence,
        **{f"{k}_part": round(x.parts.get(k, 0), 2) for k in ("topic", "traffic", "spam", "price", "link", "permanence")},
        "flags": "; ".join(x.flags),
        "reject_reason": c.reject_reason,
        "topic_fit": l.topic_fit if l else None,
        "topic_reason": l.topic_reason if l else "",
        "spam_suspicion": l.spam_suspicion if l else None,
        "spam_reason": l.spam_reason if l else "",
        "monthly_visits": c.monthly_visits,
        "traffic_source": c.traffic_source,
        "traffic_checked": c.traffic_checked,
        "traffic_trend": c.traffic_trend,
        "price_usd": c.price_usd,
        "payment_methods": "; ".join(c.payment_methods),
        "link_type": c.link_type,
        "permanence": c.permanence,
        "last_post": s.last_post,
        "write_for_us_url": s.write_for_us_url,
        "offtopic_hits": "; ".join(s.offtopic_hits),
        "outbound_ratio": s.outbound_ratio,
        "contact": c.contact,
        "notes": c.notes,
    }
    return [values[h] for h in HEADERS]


def write_xlsx(
    path: str | Path, scored: list[ScoredCandidate], shortlist: list[ScoredCandidate], method_lines: list[str]
) -> None:
    """Write scores, shortlist, and method sheets."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Scores"
    for sheet, rows in ((ws, scored), (wb.create_sheet("Shortlist"), shortlist)):
        sheet.append(HEADERS)
        for cell in sheet[1]:
            cell.font = HEAD_FONT
            cell.fill = HEAD_FILL
            cell.alignment = Alignment(vertical="center")
        sheet.row_dimensions[1].height = 22
        for item in rows:
            sheet.append(_row(item))
            for cell in sheet[sheet.max_row]:
                cell.font = BODY_FONT
                cell.alignment = Alignment(vertical="top")
                cell.border = RULE
                if "rejected" in item.flags:
                    cell.fill = REJECT_FILL
            score = sheet.cell(sheet.max_row, HEADERS.index("score") + 1)
            score.font = Font(name=FONT, size=10, bold=True, color=SIGNAL)
        sheet.freeze_panes = "C2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.sheet_properties.tabColor = LANE
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = min(
                42, max(10, max(len(str(c.value or "")) for c in col) + 2)
            )
    sl = wb["Shortlist"]
    total = [None] * len(HEADERS)
    total[0] = "TOTAL"
    total[HEADERS.index("price_usd")] = sum(x.candidate.price_usd or 0 for x in shortlist)
    sl.append(total)
    for cell in sl[sl.max_row]:
        cell.font = Font(name=FONT, size=10, bold=True, color=INK)
        cell.fill = TOTAL_FILL
    method = wb.create_sheet("Method")
    method.append(["Scoring method"])
    method["A1"].font = Font(name=FONT, size=14, bold=True, color=INK)
    for line in method_lines:
        method.append([line])
        method.cell(method.max_row, 1).font = BODY_FONT
    method.column_dimensions["A"].width = 130
    method.sheet_properties.tabColor = INK
    wb.save(path)

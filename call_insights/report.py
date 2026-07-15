"""Build a pivot-ready, chart-rich Excel report from one or more analyzed calls.

Design choices that satisfy "dropdown format, pivotable, graphical view":

* Every data sheet is a native Excel **Table** -> each column header gets a
  filter dropdown, and the range is ready to drop straight into a PivotTable
  (Insert > PivotTable picks the table up by name).
* Data is stored in **tidy/long format** (one metric per row, one reason per
  row) which is exactly the shape PivotTables want.
* A **Dashboard** sheet holds headline KPIs plus native bar charts so there is a
  graphical view without any manual steps.
"""

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

# --- styling helpers ---------------------------------------------------------
_HEADER_FILL = PatternFill("solid", fgColor="1F3864")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_TITLE_FONT = Font(bold=True, size=16, color="1F3864")
_KPI_FONT = Font(bold=True, size=13)
_THIN = Side(style="thin", color="D9D9D9")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def build_report(calls, output_path):
    """Write an .xlsx report.

    `calls` is a list of dicts, each: {"meta": {...}, "analysis": {...},
    "transcript": "..."}. A single call is just a one-item list.
    """
    wb = Workbook()
    wb.remove(wb.active)  # drop default sheet; we create named ones below

    _sheet_dashboard(wb, calls)
    _sheet_scorecard(wb, calls)
    _sheet_reasons(wb, calls)
    _sheet_recommendations(wb, calls)
    _sheet_key_moments(wb, calls)
    _sheet_transcripts(wb, calls)

    wb.save(output_path)
    return output_path


# --- sheets ------------------------------------------------------------------
def _sheet_dashboard(wb, calls):
    ws = wb.create_sheet("Dashboard")
    ws.sheet_view.showGridLines = False
    ws["A1"] = "Sales Call Quality — Insights Dashboard"
    ws["A1"].font = _TITLE_FONT
    ws.merge_cells("A1:F1")

    # KPI block (average across the provided calls).
    n = len(calls)
    avg_score = _avg(c["analysis"]["overall_score"] for c in calls)
    sales = sum(1 for c in calls if c["analysis"]["outcome"] == "Sale")
    avg_talk = _avg(c["analysis"].get("agent_talk_ratio_pct", 0) for c in calls)

    kpis = [
        ("Calls analyzed", n),
        ("Avg quality score", f"{avg_score:.0f}/100"),
        ("Conversion", f"{sales}/{n} ({(100 * sales / n) if n else 0:.0f}%)"),
        ("Avg agent talk ratio", f"{avg_talk:.0f}%"),
    ]
    row = 3
    for i, (label, value) in enumerate(kpis):
        col = 1 + i * 2
        c = ws.cell(row=row, column=col, value=label)
        c.font = Font(bold=True, color="595959")
        v = ws.cell(row=row + 1, column=col, value=value)
        v.font = _KPI_FONT

    # Average score per rubric category -> the data behind the bar chart.
    cats = [name for name, _ in _categories(calls)]
    ws.cell(row=6, column=1, value="Category").font = _HEADER_FONT
    ws.cell(row=6, column=2, value="Avg Score (/10)").font = _HEADER_FONT
    ws.cell(row=6, column=1).fill = _HEADER_FILL
    ws.cell(row=6, column=2).fill = _HEADER_FILL
    for i, cat in enumerate(cats):
        r = 7 + i
        ws.cell(row=r, column=1, value=cat)
        ws.cell(row=r, column=2, value=round(_avg(_cat_score(c, cat) for c in calls), 2))

    _bar_chart(
        ws,
        title="Average score by category",
        min_row=6,
        max_row=6 + len(cats),
        cat_col=1,
        val_col=2,
        anchor="D6",
        y_title="Score /10",
    )

    # Lost-sale reason frequency -> second chart.
    reason_counts = _reason_counts(calls)
    start = 7 + len(cats) + 2
    ws.cell(row=start, column=1, value="Lost-sale reason").font = _HEADER_FONT
    ws.cell(row=start, column=2, value="Count").font = _HEADER_FONT
    ws.cell(row=start, column=1).fill = _HEADER_FILL
    ws.cell(row=start, column=2).fill = _HEADER_FILL
    for i, (reason, count) in enumerate(reason_counts):
        r = start + 1 + i
        ws.cell(row=r, column=1, value=reason)
        ws.cell(row=r, column=2, value=count)
    if reason_counts:
        _bar_chart(
            ws,
            title="Why the sale did not happen",
            min_row=start,
            max_row=start + len(reason_counts),
            cat_col=1,
            val_col=2,
            anchor=f"D{start}",
            y_title="Occurrences",
        )

    ws.column_dimensions["A"].width = 34
    for col in "BCDEFG":
        ws.column_dimensions[col].width = 16


def _sheet_scorecard(wb, calls):
    """Tidy long format: one row per (call, category). Ideal pivot source."""
    headers = ["Call ID", "Agent", "Customer", "Date", "Duration (min)",
               "Product", "Outcome", "Category", "Weight", "Score (/10)",
               "Weighted %", "Comment"]
    rows = []
    for c in calls:
        m = c["meta"]
        a = c["analysis"]
        for row in a["scorecard"]:
            weight = row.get("weight", 1)
            score = row.get("score", 0)
            rows.append([
                m.get("call_id"), m.get("agent"), m.get("customer"),
                m.get("date"), m.get("duration_min"), m.get("product"),
                a.get("outcome"), row.get("category"), weight, score,
                round((score / 10) * weight, 2), row.get("comment"),
            ])
    _table_sheet(wb, "Scorecard", headers, rows, "ScorecardTbl", wide_col=12)


def _sheet_reasons(wb, calls):
    headers = ["Call ID", "Agent", "Outcome", "Reason", "Severity",
               "Evidence", "Timestamp"]
    rows = []
    for c in calls:
        m, a = c["meta"], c["analysis"]
        for r in a.get("lost_sale_reasons", []):
            rows.append([
                m.get("call_id"), m.get("agent"), a.get("outcome"),
                r.get("reason"), r.get("severity"), r.get("evidence"),
                r.get("timestamp"),
            ])
    if not rows:
        rows.append(["—", "—", "Sale", "No lost-sale reasons", "—", "—", "—"])
    _table_sheet(wb, "Why No Sale", headers, rows, "ReasonsTbl", wide_col=6)


def _sheet_recommendations(wb, calls):
    headers = ["Call ID", "Agent", "Priority", "Area", "Recommendation",
               "Expected Impact"]
    rows = []
    priority_rank = {"High": 0, "Medium": 1, "Low": 2}
    for c in calls:
        m, a = c["meta"], c["analysis"]
        for r in a.get("recommendations", []):
            rows.append([
                m.get("call_id"), m.get("agent"), r.get("priority"),
                r.get("area"), r.get("recommendation"), r.get("expected_impact"),
            ])
    rows.sort(key=lambda r: priority_rank.get(r[2], 3))
    _table_sheet(wb, "Recommendations", headers, rows, "RecoTbl", wide_col=5)


def _sheet_key_moments(wb, calls):
    headers = ["Call ID", "Timestamp", "Speaker", "Moment", "Quote"]
    rows = []
    for c in calls:
        m, a = c["meta"], c["analysis"]
        for k in a.get("key_moments", []):
            rows.append([
                m.get("call_id"), k.get("timestamp"), k.get("speaker"),
                k.get("moment"), k.get("quote"),
            ])
    if not rows:
        rows.append(["—", "—", "—", "No key moments captured", "—"])
    _table_sheet(wb, "Key Moments", headers, rows, "MomentsTbl", wide_col=5)


def _sheet_transcripts(wb, calls):
    ws = wb.create_sheet("Transcripts")
    ws["A1"] = "Call ID"
    ws["B1"] = "Transcript"
    for cell in ("A1", "B1"):
        ws[cell].font = _HEADER_FONT
        ws[cell].fill = _HEADER_FILL
    r = 2
    for c in calls:
        ws.cell(row=r, column=1, value=c["meta"].get("call_id"))
        cell = ws.cell(row=r, column=2, value=c.get("transcript", ""))
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 120


# --- low-level builders ------------------------------------------------------
def _table_sheet(wb, name, headers, rows, table_name, wide_col=None):
    ws = wb.create_sheet(name)
    ws.append(headers)
    for cell in ws[1]:
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(vertical="center")
    for row in rows:
        ws.append(row)
    for row in ws.iter_rows(min_row=2, max_row=len(rows) + 1, max_col=len(headers)):
        for cell in row:
            cell.border = _BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    last_col = get_column_letter(len(headers))
    ref = f"A1:{last_col}{len(rows) + 1}"
    table = Table(displayName=table_name, ref=ref)
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2", showRowStripes=True, showColumnStripes=False
    )
    ws.add_table(table)  # <- gives every header a filter dropdown

    for i in range(len(headers)):
        col = get_column_letter(i + 1)
        ws.column_dimensions[col].width = 55 if (i + 1) == wide_col else 18
    ws.freeze_panes = "A2"
    return ws


def _bar_chart(ws, title, min_row, max_row, cat_col, val_col, anchor, y_title):
    chart = BarChart()
    chart.type = "col"
    chart.title = title
    chart.y_axis.title = y_title
    chart.legend = None
    chart.height = 8
    chart.width = 16
    data = Reference(ws, min_col=val_col, min_row=min_row, max_row=max_row)
    cats = Reference(ws, min_col=cat_col, min_row=min_row + 1, max_row=max_row)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    ws.add_chart(chart, anchor)


# --- aggregation helpers -----------------------------------------------------
def _categories(calls):
    # Prefer the canonical order from the first call's scorecard.
    if calls:
        return [(r["category"], r.get("weight", 1)) for r in calls[0]["analysis"]["scorecard"]]
    return []


def _cat_score(call, category):
    for row in call["analysis"]["scorecard"]:
        if row["category"] == category:
            return row.get("score", 0)
    return 0


def _reason_counts(calls):
    counts = {}
    for c in calls:
        for r in c["analysis"].get("lost_sale_reasons", []):
            reason = r.get("reason", "Unknown")
            counts[reason] = counts.get(reason, 0) + 1
    return sorted(counts.items(), key=lambda kv: kv[1], reverse=True)


def _avg(values):
    values = list(values)
    return sum(values) / len(values) if values else 0

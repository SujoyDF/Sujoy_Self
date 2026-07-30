"""Offline tests for Call Insights: normalization + Excel report generation.

These do not hit any API. They validate the parts we control: schema
normalization and the pivotable/charted workbook.
"""

import openpyxl

from call_insights import analyze as ci_analyze
from call_insights import config
from call_insights.report import build_report


def _fake_analysis():
    """A model-shaped dict missing some categories, to exercise _normalize."""
    return {
        "summary": "Agent pitched the lounge membership; customer hesitated on price.",
        "outcome": "No Sale",
        "customer_sentiment": "Neutral",
        "agent_sentiment": "Positive",
        "agent_talk_ratio_pct": 68,
        "buying_signals": ["How much per year?"],
        "scorecard": [
            {"category": "Opening & Rapport", "score": 8, "comment": "Warm open."},
            {"category": "Needs Discovery", "score": 4, "comment": "Few questions asked."},
            # Remaining categories intentionally omitted -> must be backfilled.
        ],
        "lost_sale_reasons": [
            {"reason": "Price / Budget", "severity": "High",
             "evidence": "That's more than I expected.", "timestamp": "03:12"},
        ],
        "recommendations": [
            {"priority": "High", "area": "Needs Discovery",
             "recommendation": "Ask about travel frequency before pitching price.",
             "expected_impact": "Anchors value so price feels justified."},
        ],
        "key_moments": [
            {"timestamp": "03:12", "speaker": "Customer",
             "moment": "Price objection", "quote": "That's more than I expected."},
        ],
    }


def test_normalize_fills_all_categories():
    data = ci_analyze._normalize(_fake_analysis())
    names = [row["category"] for row in data["scorecard"]]
    assert names == [name for name, _ in config.SCORECARD_CATEGORIES]
    # Every backfilled row has a weight and a clamped score.
    for row in data["scorecard"]:
        assert "weight" in row
        assert 0 <= row["score"] <= 10


def test_overall_score_is_weighted_and_in_range():
    data = ci_analyze._normalize(_fake_analysis())
    assert 0 <= data["overall_score"] <= 100


def test_clamp_handles_bad_values():
    assert ci_analyze._clamp("not a number", 0, 10) == 0
    assert ci_analyze._clamp(99, 0, 10) == 10
    assert ci_analyze._clamp(-5, 0, 10) == 0


def test_build_report_creates_pivotable_sheets(tmp_path):
    analysis = ci_analyze._normalize(_fake_analysis())
    calls = [{
        "meta": {"call_id": "call-001", "agent": "Priya", "customer": "Mr. Rao",
                 "date": "2026-07-15", "duration_min": 6.2, "product": "Lounge"},
        "analysis": analysis,
        "transcript": "[00:00-00:05] Hello, thanks for calling.",
    }]
    out = tmp_path / "report.xlsx"
    build_report(calls, str(out))

    wb = openpyxl.load_workbook(out)
    expected = {"Dashboard", "Scorecard", "Why No Sale", "Recommendations",
                "Key Moments", "Transcripts"}
    assert expected.issubset(set(wb.sheetnames))

    # Scorecard sheet must be a real Excel Table (that's what gives dropdowns
    # and makes it pivot-ready) with one row per rubric category.
    ws = wb["Scorecard"]
    assert "ScorecardTbl" in ws.tables
    assert ws.max_row == 1 + len(config.SCORECARD_CATEGORIES)

    # Dashboard must carry at least one chart (graphical view).
    assert len(wb["Dashboard"]._charts) >= 1

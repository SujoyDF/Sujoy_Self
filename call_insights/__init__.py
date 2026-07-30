"""Call Insights - analyze sales call recordings for quality, lost-sale
reasons, and coaching recommendations, then export a pivotable Excel report.

Typical usage::

    from call_insights import analyze_recording

    result = analyze_recording("call.mp3", agent="Priya", customer="Mr. Rao")
    result.to_excel("report.xlsx")
"""

from .pipeline import analyze_recording, analyze_transcript, AnalysisResult

__all__ = ["analyze_recording", "analyze_transcript", "AnalysisResult"]

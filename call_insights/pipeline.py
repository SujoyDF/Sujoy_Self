"""High-level orchestration: recording -> transcript -> analysis -> report."""

import datetime as _dt
import os

from . import analyze as _analyze
from . import report as _report
from . import transcribe as _transcribe


class AnalysisResult:
    """The full result for one call. Convenience wrapper around the raw dicts."""

    def __init__(self, meta, analysis, transcript):
        self.meta = meta
        self.analysis = analysis
        self.transcript = transcript

    # Handy shortcuts -------------------------------------------------------
    @property
    def outcome(self):
        return self.analysis.get("outcome")

    @property
    def overall_score(self):
        return self.analysis.get("overall_score")

    @property
    def summary(self):
        return self.analysis.get("summary")

    def as_call(self):
        """Shape expected by report.build_report."""
        return {"meta": self.meta, "analysis": self.analysis, "transcript": self.transcript}

    def to_excel(self, output_path):
        """Write a single-call Excel report and return the path."""
        return _report.build_report([self.as_call()], output_path)

    def __repr__(self):
        return f"<AnalysisResult {self.meta.get('call_id')} {self.outcome} {self.overall_score}/100>"


def analyze_transcript(transcript_text, *, call_id=None, agent="Unknown",
                       customer="Unknown", product="", date=None,
                       duration_min=None):
    """Analyze an already-transcribed call. Skips speech-to-text entirely."""
    meta = _meta(call_id, agent, customer, product, date, duration_min)
    analysis = _analyze.analyze(transcript_text)
    return AnalysisResult(meta, analysis, transcript_text)


def analyze_recording(audio_path, *, call_id=None, agent="Unknown",
                      customer="Unknown", product="", date=None, language=None):
    """Transcribe an audio file, analyze it, and return an AnalysisResult."""
    text, segments = _transcribe.transcribe(audio_path, language=language)
    labeled = _transcribe.segments_to_text(segments) or text
    duration_min = round(segments[-1].end / 60, 1) if segments and segments[-1].end else None

    meta = _meta(
        call_id or os.path.splitext(os.path.basename(audio_path))[0],
        agent, customer, product, date, duration_min,
    )
    analysis = _analyze.analyze(labeled)
    return AnalysisResult(meta, analysis, labeled)


def build_batch_report(results, output_path):
    """Combine several AnalysisResult objects into one pivotable report."""
    calls = [r.as_call() for r in results]
    return _report.build_report(calls, output_path)


def _meta(call_id, agent, customer, product, date, duration_min):
    return {
        "call_id": call_id or _dt.datetime.now().strftime("call-%Y%m%d-%H%M%S"),
        "agent": agent,
        "customer": customer,
        "product": product,
        "date": date or _dt.date.today().isoformat(),
        "duration_min": duration_min,
    }

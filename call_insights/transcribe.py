"""Turn an audio recording into a timestamped transcript.

Primary path uses the OpenAI Whisper API (the `openai` SDK is already installed
in this environment). Whisper does not label speakers, so we return timestamped
segments and let the analysis step infer Agent vs. Customer from the content.
For true speaker diarization you can pre-process with pyannote and pass a
ready-made transcript to `analyze_transcript` instead.
"""

import os

from . import config


class Segment:
    """One chunk of speech with its start/end time (seconds) and text."""

    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.text = text.strip()

    def timestamp(self):
        return f"{_fmt(self.start)}-{_fmt(self.end)}"

    def __repr__(self):
        return f"Segment({self.timestamp()}: {self.text[:40]!r})"


def _fmt(seconds):
    if seconds is None:
        return "??:??"
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def transcribe(audio_path, language=None):
    """Transcribe `audio_path` and return (plain_text, [Segment, ...]).

    `language` is an optional ISO-639-1 hint (e.g. "en", "hi") that improves
    accuracy for known languages.
    """
    if not os.path.exists(audio_path):
        raise FileNotFoundError(audio_path)

    size = os.path.getsize(audio_path)
    if size > config.MAX_AUDIO_BYTES:
        raise ValueError(
            f"{audio_path} is {size / 1e6:.1f} MB; the Whisper API limit is 25 MB. "
            "Compress it (e.g. to 64 kbps mono MP3) or split it into shorter clips."
        )

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - environment guard
        raise RuntimeError(
            "The 'openai' package is required for transcription. Install it with "
            "'pip install openai'."
        ) from exc

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Transcription uses the OpenAI Whisper API. "
            "Set the key, or pass an already-prepared transcript to analyze_transcript()."
        )

    client = OpenAI()
    with open(audio_path, "rb") as fh:
        response = client.audio.transcriptions.create(
            model=config.STT_MODEL,
            file=fh,
            language=language,
            response_format="verbose_json",
            timestamp_granularities=["segment"],
        )

    segments = []
    for seg in getattr(response, "segments", None) or []:
        segments.append(
            Segment(
                start=_get(seg, "start"),
                end=_get(seg, "end"),
                text=_get(seg, "text") or "",
            )
        )

    text = getattr(response, "text", "") or " ".join(s.text for s in segments)
    if not segments and text:
        # Older/alternate responses may lack segments; keep the flat text usable.
        segments = [Segment(0, None, text)]
    return text.strip(), segments


def _get(obj, key):
    """Read an attribute or dict key (SDK returns pydantic-ish objects)."""
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def segments_to_text(segments):
    """Render segments as a timestamped transcript block."""
    return "\n".join(f"[{s.timestamp()}] {s.text}" for s in segments)

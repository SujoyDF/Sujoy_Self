"""Shared configuration: model defaults, provider detection, and the fixed
taxonomies that make reports consistent (and therefore pivotable) across calls.
"""

import os

# --- Transcription -----------------------------------------------------------
# OpenAI Whisper API model. "whisper-1" is broadly available; newer accounts can
# override with e.g. "gpt-4o-transcribe" via the CALL_INSIGHTS_STT_MODEL env var.
STT_MODEL = os.getenv("CALL_INSIGHTS_STT_MODEL", "whisper-1")

# Whisper API rejects files larger than this (25 MB). We warn above 24 MB.
MAX_AUDIO_BYTES = 24 * 1024 * 1024

# --- Analysis LLM ------------------------------------------------------------
# Preferred provider is Claude; we fall back to OpenAI when only that key/SDK is
# present. Override the provider explicitly with CALL_INSIGHTS_PROVIDER.
ANTHROPIC_MODEL = os.getenv("CALL_INSIGHTS_ANTHROPIC_MODEL", "claude-sonnet-5")
OPENAI_MODEL = os.getenv("CALL_INSIGHTS_OPENAI_MODEL", "gpt-4o")


def detect_provider():
    """Return "anthropic" or "openai" based on env override and available keys.

    Order of preference: explicit CALL_INSIGHTS_PROVIDER, then Anthropic (if the
    SDK and key exist), then OpenAI.
    """
    forced = os.getenv("CALL_INSIGHTS_PROVIDER", "").strip().lower()
    if forced in ("anthropic", "openai"):
        return forced

    has_anthropic_sdk = _module_available("anthropic")
    if has_anthropic_sdk and os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    # Last resort: whatever SDK is importable, so the error message is useful.
    return "anthropic" if has_anthropic_sdk else "openai"


def _module_available(name):
    import importlib.util

    return importlib.util.find_spec(name) is not None


# --- Scorecard rubric --------------------------------------------------------
# Fixed set of categories scored 0-10. Keeping these stable across every call is
# what lets the exported data be pivoted and averaged meaningfully.
SCORECARD_CATEGORIES = [
    ("Opening & Rapport", 10),
    ("Needs Discovery", 20),
    ("Product Knowledge & Pitch", 15),
    ("Value & Benefit Communication", 15),
    ("Objection Handling", 15),
    ("Closing / Ask for the Sale", 15),
    ("Communication & Listening", 5),
    ("Compliance & Professionalism", 5),
]

# Fixed taxonomy for *why the sale did not happen*. The model must map every
# reason it finds to one of these buckets so counts pivot cleanly.
LOST_SALE_REASONS = [
    "Price / Budget",
    "No or Weak Need",
    "Lack of Trust or Credibility",
    "Wrong Timing",
    "Competitor Preference",
    "Not the Decision Maker",
    "Weak Follow-up / No Next Step",
    "Poor Objection Handling",
    "Product / Fit Gap",
    "Agent Rapport / Communication",
]

OUTCOMES = ["Sale", "No Sale", "Follow-up Scheduled", "Undetermined"]

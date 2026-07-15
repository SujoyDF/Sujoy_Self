"""LLM-powered analysis of a sales-call transcript.

Produces a strict, fixed-shape result (scores against a rubric, lost-sale
reasons from a fixed taxonomy, recommendations, key moments) so that every call
exports into the same columns and can be pivoted/averaged across many calls.

Provider is pluggable: Claude (preferred) or OpenAI, chosen by `config.detect_provider`.
"""

import json

from . import config

# The instruction block shared by both providers. We ask for JSON only.
_SYSTEM = """You are a senior sales-quality analyst and call-coaching expert.
You are given the transcript of a single outbound/inbound sales call. Analyze it
objectively and return ONLY a JSON object (no prose, no markdown) that matches
the schema described by the user. Infer who is the Agent (salesperson) and who is
the Customer from context. Base every score and reason strictly on evidence in
the transcript; do not invent facts. Quote short snippets as evidence."""


def _schema_instructions():
    cats = "\n".join(f'    - "{name}" (weight {w})' for name, w in config.SCORECARD_CATEGORIES)
    reasons = "\n".join(f'    - "{r}"' for r in config.LOST_SALE_REASONS)
    outcomes = ", ".join(f'"{o}"' for o in config.OUTCOMES)
    return f"""Return a JSON object with EXACTLY these keys:

{{
  "summary": "<=40 word neutral summary of the call and outcome",
  "outcome": one of [{outcomes}],
  "overall_score": integer 0-100 (weighted quality score),
  "customer_sentiment": "Positive" | "Neutral" | "Negative",
  "agent_sentiment": "Positive" | "Neutral" | "Negative",
  "agent_talk_ratio_pct": integer 0-100 (estimated share of words spoken by the agent),
  "buying_signals": ["short phrases the customer said that showed interest", ...],
  "scorecard": [
     {{ "category": <one of the categories below, all 8 present>,
        "score": integer 0-10,
        "comment": "one sentence of evidence-based justification" }}
  ],
  "lost_sale_reasons": [
     {{ "reason": <one of the reason categories below>,
        "severity": "High" | "Medium" | "Low",
        "evidence": "short quote or paraphrase from the call",
        "timestamp": "mm:ss or empty string" }}
  ],
  "recommendations": [
     {{ "priority": "High" | "Medium" | "Low",
        "area": <one of the scorecard categories>,
        "recommendation": "specific, actionable coaching point",
        "expected_impact": "what improves if the agent does this" }}
  ],
  "key_moments": [
     {{ "timestamp": "mm:ss or empty string",
        "speaker": "Agent" | "Customer",
        "moment": "what happened",
        "quote": "short quote" }}
  ]
}}

The 8 scorecard categories (include ALL of them, even if the score is 0):
{cats}

`lost_sale_reasons` MUST only use these reason values (include only those that
actually apply; empty list if the sale clearly happened):
{reasons}

Rules:
- Every category in `scorecard` must appear exactly once.
- If outcome is "Sale", `lost_sale_reasons` may be empty.
- Keep all strings concise. Output valid JSON only."""


def analyze(transcript_text):
    """Analyze a transcript string and return the parsed dict (validated shape).

    Raises RuntimeError with actionable guidance if no provider is configured.
    """
    provider = config.detect_provider()
    user_prompt = (
        _schema_instructions()
        + "\n\n=== CALL TRANSCRIPT ===\n"
        + transcript_text.strip()
        + "\n=== END TRANSCRIPT ==="
    )

    if provider == "anthropic":
        raw = _call_anthropic(_SYSTEM, user_prompt)
    else:
        raw = _call_openai(_SYSTEM, user_prompt)

    data = _parse_json(raw)
    return _normalize(data)


def _call_anthropic(system, user):
    try:
        import anthropic
    except ImportError as exc:
        raise RuntimeError(
            "Provider resolved to 'anthropic' but the SDK is missing. Run "
            "'pip install anthropic' and set ANTHROPIC_API_KEY, or set "
            "CALL_INSIGHTS_PROVIDER=openai."
        ) from exc

    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=config.ANTHROPIC_MODEL,
        max_tokens=4000,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(block.text for block in msg.content if block.type == "text")


def _call_openai(system, user):
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError(
            "Provider resolved to 'openai' but the SDK is missing. Run "
            "'pip install openai' and set OPENAI_API_KEY."
        ) from exc

    client = OpenAI()
    resp = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return resp.choices[0].message.content


def _parse_json(raw):
    raw = (raw or "").strip()
    # Strip accidental markdown fences.
    if raw.startswith("```"):
        raw = raw.split("```", 2)[1]
        if raw.lstrip().lower().startswith("json"):
            raw = raw.lstrip()[4:]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Best effort: grab the outermost {...}.
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end != -1:
            return json.loads(raw[start : end + 1])
        raise


def _normalize(data):
    """Fill in any missing keys/categories so downstream code never KeyErrors."""
    data.setdefault("summary", "")
    data.setdefault("outcome", "Undetermined")
    data.setdefault("overall_score", _compute_overall(data.get("scorecard", [])))
    data.setdefault("customer_sentiment", "Neutral")
    data.setdefault("agent_sentiment", "Neutral")
    data.setdefault("agent_talk_ratio_pct", 0)
    for key in ("buying_signals", "lost_sale_reasons", "recommendations", "key_moments"):
        data.setdefault(key, [])

    # Guarantee all 8 rubric categories are present, in canonical order.
    by_name = {row.get("category"): row for row in data.get("scorecard", [])}
    scorecard = []
    for name, weight in config.SCORECARD_CATEGORIES:
        row = by_name.get(name, {})
        scorecard.append(
            {
                "category": name,
                "weight": weight,
                "score": _clamp(row.get("score", 0), 0, 10),
                "comment": row.get("comment", ""),
            }
        )
    data["scorecard"] = scorecard
    # Recompute a trustworthy weighted overall score from the normalized rubric.
    data["overall_score"] = _compute_overall(scorecard)
    return data


def _compute_overall(scorecard):
    total_w = sum(_weight(r) for r in scorecard) or 1
    weighted = sum((_clamp(r.get("score", 0), 0, 10) / 10) * _weight(r) for r in scorecard)
    return round(100 * weighted / total_w)


def _weight(row):
    if "weight" in row:
        return row["weight"]
    for name, w in config.SCORECARD_CATEGORIES:
        if name == row.get("category"):
            return w
    return 1


def _clamp(value, low, high):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return low
    return int(max(low, min(high, value)))

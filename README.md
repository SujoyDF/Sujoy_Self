# Disposition Analysis

Small helper functions for summarizing lead disposition data, plus the
**Call Insights** tool for analyzing sales-call recordings.

## Call Insights

Upload a call recording and get: a call-quality scorecard, why the sale did or
did not happen, coaching recommendations, and a **pivotable, chart-rich Excel
report** with dropdown filters.

### How it works

```
recording ──▶ transcription ──▶ LLM analysis ──▶ Excel report
 (mp3/wav)      OpenAI Whisper     Claude / OpenAI    Dashboard + pivot tables
```

* **Transcription** uses the OpenAI Whisper API (`OPENAI_API_KEY`).
* **Analysis** prefers Claude (`pip install anthropic`, `ANTHROPIC_API_KEY`) and
  falls back to OpenAI (`OPENAI_API_KEY`). Force one with
  `CALL_INSIGHTS_PROVIDER=anthropic|openai`.
* **Report** (`.xlsx`) has a **Dashboard** (KPIs + bar charts), and tidy
  **Scorecard**, **Why No Sale**, **Recommendations**, **Key Moments**, and
  **Transcripts** sheets. Each data sheet is a native Excel Table, so every
  column header has a filter dropdown and the range drops straight into a
  PivotTable (Insert ▸ PivotTable).

### Install

```
pip install -r requirements.txt
export OPENAI_API_KEY=sk-...        # transcription (+ analysis fallback)
export ANTHROPIC_API_KEY=sk-ant-... # optional, preferred for analysis
```

### Use it

Upload UI (recommended):

```
streamlit run app.py
```

Command line:

```
# One recording -> report.xlsx
python cli.py call.mp3 --agent Priya --product "Lounge Membership"

# Several recordings -> one pivotable batch report
python cli.py recordings/*.mp3 --out team_report.xlsx

# No audio? Analyze an existing transcript (no Whisper needed)
python cli.py samples/sample_transcript.txt --transcript --out report.xlsx
```

Python:

```python
from call_insights import analyze_recording

result = analyze_recording("call.mp3", agent="Priya", product="Lounge Membership")
print(result.outcome, result.overall_score, result.summary)
result.to_excel("report.xlsx")
```

## Disposition stat helpers

- `average(numbers)` - arithmetic mean of a list of numbers.
- `percentage(part, whole)` - what percent `part` is of `whole`.
- `count_by_status(records)` - tally of records by their `status` field.

## Running tests

```
pytest
```

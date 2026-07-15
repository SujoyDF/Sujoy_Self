"""Streamlit upload UI for the Call Insights tool.

Run with:  streamlit run app.py

Upload one or more call recordings, the app transcribes + analyzes each, shows
the insights on screen, and offers the pivotable Excel report for download.
"""

import os
import tempfile

import streamlit as st

from call_insights import analyze_recording
from call_insights.pipeline import build_batch_report

st.set_page_config(page_title="Call Insights", page_icon="📞", layout="wide")
st.title("📞 Sales Call Insights & Quality Analyzer")
st.caption(
    "Upload call recordings to get quality insights, why the sale did/didn't "
    "happen, coaching recommendations, and a pivotable Excel report."
)

with st.sidebar:
    st.header("Call details (optional)")
    agent = st.text_input("Agent name", value="Unknown")
    product = st.text_input("Product / offer", value="")
    language = st.text_input("Language hint (ISO code, e.g. en, hi)", value="en")
    st.divider()
    provider_ok = os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not os.getenv("OPENAI_API_KEY"):
        st.warning("Set OPENAI_API_KEY for audio transcription.")
    if not provider_ok:
        st.warning("Set OPENAI_API_KEY or ANTHROPIC_API_KEY for analysis.")

files = st.file_uploader(
    "Upload call recording(s)",
    type=["mp3", "wav", "m4a", "mp4", "webm", "ogg"],
    accept_multiple_files=True,
)

if files and st.button("Analyze", type="primary"):
    results = []
    progress = st.progress(0.0)
    for i, f in enumerate(files):
        with st.spinner(f"Transcribing & analyzing {f.name} ..."):
            suffix = os.path.splitext(f.name)[1]
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(f.getbuffer())
                tmp_path = tmp.name
            try:
                result = analyze_recording(
                    tmp_path,
                    call_id=os.path.splitext(f.name)[0],
                    agent=agent,
                    product=product,
                    language=language or None,
                )
                results.append(result)
            except Exception as exc:  # surface errors instead of crashing the app
                st.error(f"{f.name}: {exc}")
            finally:
                os.unlink(tmp_path)
        progress.progress((i + 1) / len(files))

    for result in results:
        a = result.analysis
        st.subheader(f"🎧 {result.meta['call_id']}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Quality score", f"{a['overall_score']}/100")
        c2.metric("Outcome", a["outcome"])
        c3.metric("Customer sentiment", a["customer_sentiment"])
        c4.metric("Agent talk ratio", f"{a.get('agent_talk_ratio_pct', 0)}%")
        st.write(f"**Summary:** {a['summary']}")

        left, right = st.columns(2)
        with left:
            st.markdown("**Scorecard**")
            st.dataframe(
                [{"Category": r["category"], "Score /10": r["score"]} for r in a["scorecard"]],
                hide_index=True, use_container_width=True,
            )
            st.markdown("**Why the sale did not happen**")
            reasons = a.get("lost_sale_reasons", [])
            if reasons:
                st.dataframe(
                    [{"Reason": r.get("reason"), "Severity": r.get("severity"),
                      "Evidence": r.get("evidence")} for r in reasons],
                    hide_index=True, use_container_width=True,
                )
            else:
                st.success("No lost-sale reasons — the call converted.")
        with right:
            st.markdown("**Recommendations**")
            st.dataframe(
                [{"Priority": r.get("priority"), "Area": r.get("area"),
                  "Recommendation": r.get("recommendation")} for r in a.get("recommendations", [])],
                hide_index=True, use_container_width=True,
            )

    if results:
        out = os.path.join(tempfile.gettempdir(), "call_insights_report.xlsx")
        build_batch_report(results, out)
        with open(out, "rb") as fh:
            st.download_button(
                "⬇️ Download pivotable Excel report",
                data=fh.read(),
                file_name="call_insights_report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
            )

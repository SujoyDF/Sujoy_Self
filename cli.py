"""Command-line entry point for the Call Insights tool.

Examples:
    # One recording -> report.xlsx
    python cli.py call.mp3 --agent Priya --product "Lounge Membership"

    # Several recordings -> one pivotable batch report
    python cli.py *.mp3 --out team_report.xlsx

    # Skip transcription and analyze an existing transcript file
    python cli.py transcript.txt --transcript --out report.xlsx
"""

import argparse
import json
import sys

from call_insights import analyze_recording, analyze_transcript
from call_insights.pipeline import build_batch_report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyze sales call recordings.")
    parser.add_argument("inputs", nargs="+", help="Audio files (or .txt with --transcript)")
    parser.add_argument("--out", default="call_insights_report.xlsx", help="Output .xlsx path")
    parser.add_argument("--agent", default="Unknown")
    parser.add_argument("--customer", default="Unknown")
    parser.add_argument("--product", default="")
    parser.add_argument("--language", default=None, help="ISO code hint, e.g. en, hi")
    parser.add_argument("--transcript", action="store_true",
                        help="Treat inputs as text transcripts, skip speech-to-text")
    parser.add_argument("--json", action="store_true", help="Also print each analysis as JSON")
    args = parser.parse_args(argv)

    results = []
    for path in args.inputs:
        print(f"→ Processing {path} ...", file=sys.stderr)
        if args.transcript:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
            result = analyze_transcript(
                text, call_id=path, agent=args.agent,
                customer=args.customer, product=args.product,
            )
        else:
            result = analyze_recording(
                path, agent=args.agent, customer=args.customer,
                product=args.product, language=args.language,
            )
        print(f"   {result.outcome} — {result.overall_score}/100 — {result.summary}",
              file=sys.stderr)
        if args.json:
            print(json.dumps(result.analysis, indent=2, ensure_ascii=False))
        results.append(result)

    build_batch_report(results, args.out)
    print(f"✔ Report written to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()

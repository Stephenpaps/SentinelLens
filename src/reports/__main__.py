"""Generate downloadable QA test-run reports and performance trends."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.data.storage import DEFAULT_DATABASE_PATH, TelemetryDatabase
from src.llm.client import OllamaError
from src.qa.analysis import (
    DEFAULT_TREND_LIMIT,
    MAX_TREND_LIMIT,
    build_performance_trends,
)
from src.reports.explanations import (
    ReportExplanation,
    generate_report_explanation,
)
from src.reports.models import build_test_run_report
from src.reports.rendering import (
    render_report_json,
    render_report_markdown,
    render_trends_json,
    render_trends_markdown,
    write_report_file,
)


def _render_explanation(explanation: ReportExplanation) -> str:
    lines = [
        "",
        "## Unverified local Ollama explanation",
        "",
        f"- Model: `{explanation.model}`",
        "- Status: **unverified generated text**; not a confirmed root cause.",
        f"- Summary: {explanation.summary}",
        "",
        "### Hypotheses to verify",
        "",
    ]
    if explanation.hypotheses:
        lines.extend(f"- {item}" for item in explanation.hypotheses)
    else:
        lines.append("- None generated.")
    lines.extend(["", "### Recommendations", ""])
    if explanation.recommendations:
        lines.extend(f"- {item}" for item in explanation.recommendations)
    else:
        lines.append("- None generated.")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build a deterministic QA test-run report or performance trends "
            "from SentinelLens SQLite data and print or download it."
        )
    )
    parser.add_argument("--db", default=str(DEFAULT_DATABASE_PATH))
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--baseline-run-id", default=None)
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
    )
    parser.add_argument("--output", default=None)
    parser.add_argument("--trends", action="store_true")
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_TREND_LIMIT,
        help=f"Number of recent runs for --trends (1-{MAX_TREND_LIMIT}).",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Append a local Ollama explanation (requires local Ollama).",
    )
    args = parser.parse_args(argv)

    try:
        database = TelemetryDatabase(args.db)
    except Exception as exc:
        print(f"Could not open database: {exc}")
        return 1

    if args.trends:
        try:
            trends = build_performance_trends(database, limit=args.limit)
        except (TypeError, ValueError) as exc:
            print(f"Trend report failed: {exc}")
            return 1
        text = (
            render_trends_json(trends)
            if args.format == "json"
            else render_trends_markdown(trends)
        )
    else:
        if not args.run_id:
            print("--run-id is required unless --trends is used")
            return 1
        if args.format == "json" and args.explain:
            print("--explain is only supported with --format markdown")
            return 1
        try:
            report = build_test_run_report(
                database,
                args.run_id,
                baseline_run_id=args.baseline_run_id,
            )
        except (TypeError, ValueError) as exc:
            print(f"Report failed: {exc}")
            return 1
        if args.format == "json":
            text = render_report_json(report)
        else:
            text = render_report_markdown(report)
            if args.explain:
                try:
                    explanation = generate_report_explanation(
                        database,
                        args.run_id,
                        baseline_run_id=args.baseline_run_id,
                    )
                except OllamaError as exc:
                    print(f"Explanation failed: {exc}")
                    return 1
                text += _render_explanation(explanation)

    if args.output:
        path = write_report_file(text, Path(args.output))
        print(f"Wrote report to {path}")
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

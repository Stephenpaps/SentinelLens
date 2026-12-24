"""Run the built-in local Playwright demo QA suite from the CLI."""

from __future__ import annotations

import argparse

from src.data.storage import DEFAULT_DATABASE_PATH, TelemetryDatabase
from src.demo_app.server import DEFAULT_DEMO_HOST, LOCAL_BIND_HOSTS
from src.qa.playwright_runner import (
    DEFAULT_SUITE_NAME,
    PlaywrightIntegrationError,
    run_playwright_suite,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run the local Playwright QA suite against the synthetic demo app "
            "and store correlated safe telemetry and test results in SQLite."
        )
    )
    parser.add_argument("--db", default=str(DEFAULT_DATABASE_PATH))
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--suite-name", default=DEFAULT_SUITE_NAME)
    parser.add_argument("--browser-executable", default=None)
    parser.add_argument("--host", default=DEFAULT_DEMO_HOST, choices=sorted(LOCAL_BIND_HOSTS))
    parser.add_argument("--headful", action="store_true")
    args = parser.parse_args(argv)

    database = TelemetryDatabase(args.db)
    try:
        result = run_playwright_suite(
            database,
            run_id=args.run_id,
            suite_name=args.suite_name,
            browser_executable=args.browser_executable,
            headless=not args.headful,
            host=args.host,
        )
    except PlaywrightIntegrationError as error:
        print(f"Playwright QA run failed: {error}")
        return 1
    print(
        f"QA run {result.run.run_id}: status={result.run.status} "
        f"tests={result.run.passed_count}/{result.run.test_count} passed, "
        f"telemetry_events={result.telemetry_event_count}, "
        f"base_url={result.base_url}"
    )
    for test_result in result.results:
        print(
            f"  {test_result.status.upper():7s} {test_result.test_name} "
            f"({test_result.duration_ms:.1f} ms)"
        )
    return 0 if result.run.status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

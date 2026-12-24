"""Playwright QA runner correlated with privacy-safe demo telemetry.

The runner starts the independent local demo app on loopback, attaches a
privacy-safe telemetry collector, assigns every collected request in the suite
to one unique test-run ID, executes browser tests with Python Playwright, and
stores only test outcomes plus the existing safe request metadata in SQLite.
Test credentials are the documented synthetic demo accounts only.
"""

from __future__ import annotations

import os
import secrets
import shutil
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.collection import DemoTelemetryCollector
from src.data.storage import TelemetryDatabase, TestResult, TestRun
from src.demo_app.instrumentation import RequestInstrumentation
from src.demo_app.server import (
    DEFAULT_DEMO_HOST,
    LOCAL_BIND_HOSTS,
    create_demo_server,
)
from src.demo_app.state import DemoApplication

DEFAULT_SUITE_NAME = "sentinel-demo-playwright"
PAGE_TIMEOUT_MS = 10_000
MAX_ERROR_MESSAGE_LENGTH = 600
BROWSER_PATH_ENV = "SENTINEL_LENS_BROWSER_PATH"
_BROWSER_CANDIDATES = (
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/microsoft-edge",
)


class PlaywrightIntegrationError(Exception):
    """Base error for local Playwright QA integration failures."""


class PlaywrightBrowserUnavailableError(PlaywrightIntegrationError):
    """Raised when Playwright or a local browser cannot be launched."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _generate_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"qa-{stamp}-{secrets.token_hex(3)}"


@dataclass(frozen=True, slots=True)
class PlaywrightCase:
    """One browser test case with a unique name and callable steps."""

    name: str
    description: str
    run: Callable[[Any, str], None]

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name must be a non-empty string")
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("description must be a non-empty string")
        if not callable(self.run):
            raise TypeError("run must be callable")


@dataclass(frozen=True, slots=True)
class PlaywrightRunResult:
    """Result of one Playwright suite execution and telemetry correlation."""

    run: TestRun
    results: tuple[TestResult, ...]
    telemetry_event_count: int
    base_url: str


def _login(page: Any, base_url: str) -> None:
    page.goto(base_url + "/login")
    page.fill("#username", "demo_analyst")
    page.fill("#password", "synthetic-analyst-pass")
    page.click("form[action='/login'] button[type=submit]")
    page.wait_for_url("**/dashboard")


def _case_login_page(page: Any, base_url: str) -> None:
    page.goto(base_url + "/")
    assert "Sign in - Synthetic Demo" in page.title()
    body = page.text_content("body") or ""
    assert "SentinelLens Synthetic Demo" in body
    assert "Sign in" in body
    assert page.locator("#username").count() == 1
    assert page.locator("#password").count() == 1


def _case_invalid_login_rejected(page: Any, base_url: str) -> None:
    page.goto(base_url + "/login")
    page.fill("#username", "demo_analyst")
    page.fill("#password", "wrong-synthetic-password")
    page.click("form[action='/login'] button[type=submit]")
    error = page.locator("p.error")
    error.wait_for()
    assert "Invalid username or password." in (error.text_content() or "")
    assert "/login" in page.url


def _case_login_dashboard(page: Any, base_url: str) -> None:
    _login(page, base_url)
    assert "/dashboard" in page.url
    body = page.text_content("body") or ""
    assert "Welcome" in body
    assert "Support Analyst" in body


def _case_profile_update(page: Any, base_url: str) -> None:
    _login(page, base_url)
    page.goto(base_url + "/profile")
    page.fill("#display_name", "Playwright Demo Analyst")
    page.fill("#bio", "Synthetic profile edited by local Playwright QA.")
    page.click("form[action='/profile'] button[type=submit]")
    success = page.locator("p.success")
    success.wait_for()
    assert "Profile saved." in (success.text_content() or "")
    assert page.input_value("#display_name") == "Playwright Demo Analyst"


def _case_search_workflow(page: Any, base_url: str) -> None:
    _login(page, base_url)
    page.goto(base_url + "/search")
    page.fill("#q", "privacy")
    page.click("form[action='/search'] button[type=submit]")
    results = page.locator("ul.results li")
    results.first.wait_for()
    assert results.count() == 2
    body = page.text_content("body") or ""
    assert "Demo session privacy basics" in body
    assert "Demo data retention reminder" in body


def _case_logout_flow(page: Any, base_url: str) -> None:
    _login(page, base_url)
    page.click("form[action='/logout'] button[type=submit]")
    page.wait_for_url("**/login")
    body = page.text_content("body") or ""
    assert "Sign in" in body


def default_demo_test_cases() -> tuple[PlaywrightCase, ...]:
    """Return the built-in local synthetic demo browser QA suite."""
    return (
        PlaywrightCase(
            name="login_page_renders",
            description="Login page renders branded synthetic login form.",
            run=_case_login_page,
        ),
        PlaywrightCase(
            name="invalid_login_rejected",
            description="Invalid synthetic credentials show a generic error.",
            run=_case_invalid_login_rejected,
        ),
        PlaywrightCase(
            name="login_dashboard_workflow",
            description="Valid synthetic login reaches the dashboard.",
            run=_case_login_dashboard,
        ),
        PlaywrightCase(
            name="profile_update_workflow",
            description="Authenticated profile update saves synthetic fields.",
            run=_case_profile_update,
        ),
        PlaywrightCase(
            name="search_workflow",
            description="Authenticated knowledge-base search returns matches.",
            run=_case_search_workflow,
        ),
        PlaywrightCase(
            name="logout_flow",
            description="CSRF-protected logout returns to the login page.",
            run=_case_logout_flow,
        ),
    )


def resolve_browser_executable(explicit: str | None = None) -> str | None:
    """Resolve a local Chromium-compatible browser executable.

    Precedence: explicit argument, ``SENTINEL_LENS_BROWSER_PATH`` environment
    variable, common system Chromium/Chrome paths. Returns ``None`` when no
    system executable is found so Playwright can try its installed browser.
    """
    if explicit is not None:
        if not isinstance(explicit, str) or not explicit.strip():
            raise PlaywrightBrowserUnavailableError(
                "browser_executable must be a non-empty path or None"
            )
        candidate = Path(explicit).expanduser()
        if not candidate.is_file():
            raise PlaywrightBrowserUnavailableError(
                f"Browser executable was not found: {candidate}"
            )
        return str(candidate)
    env_value = os.environ.get(BROWSER_PATH_ENV)
    if env_value:
        candidate = Path(env_value).expanduser()
        if not candidate.is_file():
            raise PlaywrightBrowserUnavailableError(
                f"{BROWSER_PATH_ENV} does not point to an existing browser: "
                f"{candidate}"
            )
        return str(candidate)
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    for path in _BROWSER_CANDIDATES:
        if Path(path).is_file():
            return path
    return None


def _format_error(error: BaseException) -> str:
    message = f"{type(error).__name__}: {error}".strip()
    single_line = " ".join(message.split())
    return single_line[:MAX_ERROR_MESSAGE_LENGTH]


def _execute_case(
    browser: Any,
    case: PlaywrightCase,
    base_url: str,
    run_id: str,
) -> TestResult:
    started_at = _utc_now_iso()
    started = time.perf_counter()
    status = "passed"
    error_message: str | None = None
    context: Any = None
    try:
        context = browser.new_context()
        page = context.new_page()
        page.set_default_timeout(PAGE_TIMEOUT_MS)
        case.run(page, base_url)
    except Exception as error:
        status = "failed"
        error_message = _format_error(error)
    finally:
        if context is not None:
            try:
                context.close()
            except Exception:
                pass
    duration_ms = max(0.0, (time.perf_counter() - started) * 1000.0)
    return TestResult(
        run_id=run_id,
        test_name=case.name,
        status=status,
        started_at=started_at,
        duration_ms=duration_ms,
        error_message=error_message,
    )


def _validate_cases(
    test_cases: Sequence[PlaywrightCase] | None,
) -> tuple[PlaywrightCase, ...]:
    cases = (
        default_demo_test_cases()
        if test_cases is None
        else tuple(test_cases)
    )
    if not cases:
        raise ValueError("at least one Playwright test case is required")
    names: set[str] = set()
    for index, case in enumerate(cases):
        if not isinstance(case, PlaywrightCase):
            raise TypeError(
                f"test_cases[{index}] must be a PlaywrightCase"
            )
        if case.name in names:
            raise ValueError("Playwright test case names must be unique")
        names.add(case.name)
    return cases


def run_playwright_suite(
    database: TelemetryDatabase,
    *,
    run_id: str | None = None,
    suite_name: str = DEFAULT_SUITE_NAME,
    browser_executable: str | None = None,
    headless: bool = True,
    host: str = DEFAULT_DEMO_HOST,
    port: int = 0,
    application: DemoApplication | None = None,
    instrumentation: RequestInstrumentation | None = None,
    test_cases: Sequence[PlaywrightCase] | None = None,
) -> PlaywrightRunResult:
    """Run one Playwright suite against the local demo app and store results.

    A temporary loopback-only demo server and :class:`DemoTelemetryCollector`
    are started for the run. Every collected request during the run receives
    the unique ``run_id``. Test outcomes go to ``test_runs``/``test_results``;
    collected request rows go to the migrated telemetry metadata columns.
    Browser/test failures are recorded as failed results; infrastructure
    failures finalize the run as ``error`` and raise
    :class:`PlaywrightIntegrationError`.
    """
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    if not isinstance(suite_name, str) or not suite_name.strip():
        raise ValueError("suite_name must be a non-empty string")
    if not isinstance(headless, bool):
        raise TypeError("headless must be a bool")
    if host not in LOCAL_BIND_HOSTS:
        raise ValueError("The demo server only binds to local loopback hosts")
    if application is not None and not isinstance(application, DemoApplication):
        raise TypeError("application must be a DemoApplication or None")
    if instrumentation is not None and not isinstance(
        instrumentation, RequestInstrumentation
    ):
        raise TypeError(
            "instrumentation must be a RequestInstrumentation or None"
        )
    cases = _validate_cases(test_cases)
    if run_id is None:
        resolved_run_id = _generate_run_id()
    elif isinstance(run_id, str) and run_id.strip():
        resolved_run_id = run_id.strip()
    else:
        raise ValueError("run_id must be a non-empty string or None")
    if database.get_test_run(resolved_run_id) is not None:
        raise ValueError(f"test run {resolved_run_id!r} already exists")

    resolved_app = application if application is not None else DemoApplication()
    resolved_instrumentation = (
        instrumentation if instrumentation is not None else RequestInstrumentation()
    )
    collector = DemoTelemetryCollector(
        database,
        instrumentation=resolved_instrumentation,
    )
    server = create_demo_server(
        host,
        port,
        application=resolved_app,
        instrumentation=resolved_instrumentation,
    )
    base_url = f"http://{host}:{server.server_port}"
    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.05},
        daemon=True,
    )
    thread.start()
    try:
        run = database.start_test_run(
            resolved_run_id,
            suite_name.strip(),
            started_at=_utc_now_iso(),
            base_url=base_url,
        )
    except Exception:
        collector.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        raise
    collector.set_active_test_run(run.run_id)
    results: list[TestResult] = []
    try:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise PlaywrightBrowserUnavailableError(
                "Python Playwright is not installed; install requirements.txt."
            ) from exc
        executable = resolve_browser_executable(browser_executable)
        with sync_playwright() as playwright:
            launch_kwargs: dict[str, object] = {"headless": headless}
            if executable is not None:
                launch_kwargs["executable_path"] = executable
                launch_kwargs["args"] = ["--no-sandbox"]
            try:
                browser = playwright.chromium.launch(**launch_kwargs)
            except Exception as exc:
                raise PlaywrightBrowserUnavailableError(
                    "Could not launch a local Chromium-compatible browser. "
                    f"Set {BROWSER_PATH_ENV}, pass --browser-executable, or "
                    "run `playwright install chromium`."
                ) from exc
            try:
                for case in cases:
                    result = _execute_case(browser, case, base_url, run.run_id)
                    database.record_test_result(result)
                    results.append(result)
            finally:
                browser.close()
        collector.set_active_test_run(None)
        collector.flush()
        finished = database.finish_test_run(run.run_id)
    except Exception as exc:
        try:
            collector.set_active_test_run(None)
        except Exception:
            pass
        try:
            collector.flush()
        except Exception:
            pass
        try:
            existing = database.get_test_run(run.run_id)
            if existing is not None and existing.status == "running":
                database.finish_test_run(
                    run.run_id,
                    status="error",
                    notes=(
                        "Playwright QA execution failed: "
                        f"{type(exc).__name__}"
                    ),
                )
        except Exception:
            pass
        if isinstance(exc, PlaywrightIntegrationError):
            raise
        raise PlaywrightIntegrationError(
            f"Playwright QA suite failed: {type(exc).__name__}: {exc}"
        ) from exc
    finally:
        try:
            collector.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
    telemetry_event_count = database.count_collected_events(
        test_run_id=run.run_id
    )
    return PlaywrightRunResult(
        run=finished,
        results=tuple(results),
        telemetry_event_count=telemetry_event_count,
        base_url=base_url,
    )


__all__ = [
    "BROWSER_PATH_ENV",
    "DEFAULT_SUITE_NAME",
    "PAGE_TIMEOUT_MS",
    "PlaywrightBrowserUnavailableError",
    "PlaywrightCase",
    "PlaywrightIntegrationError",
    "PlaywrightRunResult",
    "default_demo_test_cases",
    "resolve_browser_executable",
    "run_playwright_suite",
]

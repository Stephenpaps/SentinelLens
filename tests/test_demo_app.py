"""Tests for the independent local synthetic demo web application (Milestone 6)."""

from __future__ import annotations

import http.client
import math
import re
import threading
import time
from dataclasses import FrozenInstanceError, asdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import pytest

from src.demo_app import __main__ as demo_cli
from src.demo_app import data as demo_data
from src.demo_app.data import (
    DEMO_CREDENTIALS,
    MAX_BIO_LENGTH,
    MAX_DISPLAY_NAME_LENGTH,
    MAX_SEARCH_QUERY_LENGTH,
    SEARCH_RESULT_LIMIT,
    SyntheticAccount,
    SyntheticAccountRepository,
    SyntheticCatalog,
    SyntheticCatalogItem,
)
from src.demo_app.instrumentation import (
    ALLOWED_METHODS,
    ALLOWED_ROUTE_LABELS,
    RequestInstrumentation,
    RequestObservation,
    utc_now_iso,
)
from src.demo_app.server import (
    DEFAULT_DEMO_HOST,
    DEFAULT_DEMO_PORT,
    MAX_FORM_BYTES,
    ROUTES,
    create_demo_server,
)
from src.demo_app.state import (
    MAX_ACTIVE_SESSIONS,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    AuthenticationRequiredError,
    CsrfError,
    DemoApplication,
    SessionHandle,
)
from src.demo_app.views import (
    render_dashboard_page,
    render_error_page,
    render_login_page,
    render_not_found_page,
    render_profile_page,
    render_search_page,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEMO_SOURCE_DIR = PROJECT_ROOT / "src" / "demo_app"


# ---------------------------------------------------------------------------
# Synthetic data: accounts, authentication, and catalog
# ---------------------------------------------------------------------------


def test_default_demo_credentials_authenticate_synthetic_accounts() -> None:
    repository = SyntheticAccountRepository()
    assert len(DEMO_CREDENTIALS) == 3
    for username, password in DEMO_CREDENTIALS:
        account = repository.authenticate(username, password)
        assert account is not None
        assert account.username == username
        assert account.email.endswith("@example.invalid")
        assert repository.get(username) == account


def test_authentication_rejects_wrong_password_unknown_user_and_non_strings() -> None:
    repository = SyntheticAccountRepository()
    assert repository.authenticate("demo_analyst", "wrong-password") is None
    assert repository.authenticate("missing_user", "synthetic-analyst-pass") is None
    assert repository.authenticate("demo_analyst", 123) is None
    assert repository.authenticate(None, "synthetic-analyst-pass") is None
    assert repository.authenticate("demo_analyst", None) is None


def test_authentication_strips_surrounding_username_whitespace() -> None:
    repository = SyntheticAccountRepository()
    account = repository.authenticate(
        "  demo_manager  ", "synthetic-manager-pass"
    )
    assert account is not None
    assert account.username == "demo_manager"


def test_passwords_are_stored_only_as_salted_pbkdf2_hashes() -> None:
    repository = SyntheticAccountRepository()
    for username, password in DEMO_CREDENTIALS:
        salt_hex, digest_hex = repository._credentials[username]
        assert len(salt_hex) == 32
        assert len(digest_hex) == 64
        assert int(digest_hex, 16) >= 0
        assert digest_hex != password
        assert password not in salt_hex
        assert password not in digest_hex
    stored = repr(repository._credentials)
    for _, password in DEMO_CREDENTIALS:
        assert password not in stored
    assert all(salt for salt, _ in repository._credentials.values())
    salts = [salt for salt, _ in repository._credentials.values()]
    assert len(set(salts)) == len(salts)


def test_repository_rejects_duplicate_usernames_and_orphan_credentials() -> None:
    account = SyntheticAccount(
        account_id="DEMO-1",
        username="dupe",
        display_name="Dupe",
        role="Role",
        team="Team",
        email="dupe@example.invalid",
        bio="",
    )
    with pytest.raises(ValueError, match="duplicate synthetic username"):
        SyntheticAccountRepository(accounts=[account, account], credentials=[])
    with pytest.raises(ValueError, match="no matching synthetic account"):
        SyntheticAccountRepository(accounts=[account], credentials=[("other", "pw")])
    with pytest.raises(ValueError, match="non-empty"):
        SyntheticAccountRepository(accounts=[account], credentials=[("dupe", "")])
    with pytest.raises(TypeError, match="SyntheticAccount"):
        SyntheticAccountRepository(accounts=["not-an-account"], credentials=[])


def test_repository_lists_usernames_and_get_missing_returns_none() -> None:
    repository = SyntheticAccountRepository()
    assert repository.usernames() == ("demo_analyst", "demo_manager", "demo_qa")
    assert repository.get("unknown") is None


def test_profile_update_trims_values_and_persists() -> None:
    repository = SyntheticAccountRepository()
    updated = repository.update_profile(
        "demo_analyst",
        display_name="  Updated Analyst  ",
        bio="  New synthetic bio.  ",
    )
    assert updated.display_name == "Updated Analyst"
    assert updated.bio == "New synthetic bio."
    assert repository.get("demo_analyst") == updated
    assert updated.role == "Support Analyst"
    assert updated.email == "demo.analyst@example.invalid"


@pytest.mark.parametrize(
    ("display_name", "bio", "message"),
    [
        ("   ", "bio", "Display name must not be empty"),
        ("Name", "x" * (MAX_BIO_LENGTH + 1), "Bio must be at most"),
        ("x" * (MAX_DISPLAY_NAME_LENGTH + 1), "bio", "Display name must be at most"),
        ("Bad\x00Name", "bio", "invalid control characters"),
        ("Name", "Bad\x7fBio", "invalid control characters"),
    ],
)
def test_profile_update_rejects_invalid_values(
    display_name: str, bio: str, message: str
) -> None:
    repository = SyntheticAccountRepository()
    original = repository.get("demo_analyst")
    with pytest.raises(ValueError, match=message):
        repository.update_profile("demo_analyst", display_name=display_name, bio=bio)
    assert repository.get("demo_analyst") == original


def test_profile_update_allows_empty_bio_and_rejects_non_strings_and_unknown_user() -> None:
    repository = SyntheticAccountRepository()
    updated = repository.update_profile("demo_analyst", display_name="Name", bio="")
    assert updated.bio == ""
    with pytest.raises(ValueError, match="must be a string"):
        repository.update_profile("demo_analyst", display_name=123, bio="")
    with pytest.raises(ValueError, match="must be a string"):
        repository.update_profile("demo_analyst", display_name="Name", bio=None)
    with pytest.raises(ValueError, match="does not exist"):
        repository.update_profile("missing", display_name="Name", bio="")


def test_synthetic_account_is_immutable() -> None:
    account = SyntheticAccountRepository().get("demo_analyst")
    assert account is not None
    with pytest.raises(FrozenInstanceError):
        account.display_name = "Changed"  # type: ignore[misc]


def test_default_catalog_items_are_synthetic_and_searchable() -> None:
    catalog = SyntheticCatalog()
    items = catalog.all_items()
    assert isinstance(items, tuple)
    assert len(items) == 12
    assert all(isinstance(item, SyntheticCatalogItem) for item in items)
    assert all(item.item_id.startswith("KB-") for item in items)
    assert all(item.title and item.category and item.summary for item in items)


def test_catalog_search_matches_title_category_and_summary_case_insensitively() -> None:
    catalog = SyntheticCatalog()
    assert {item.item_id for item in catalog.search("DASHBOARD")} >= {"KB-002"}
    privacy = {item.item_id for item in catalog.search("privacy")}
    assert {"KB-007", "KB-010"} <= privacy
    latency = catalog.search("  latency  ")
    assert [item.item_id for item in latency] == ["KB-005"]


@pytest.mark.parametrize("query", ["", "   ", "\t\n"])
def test_catalog_search_rejects_blank_queries(query: str) -> None:
    with pytest.raises(ValueError, match="Enter a search term"):
        SyntheticCatalog().search(query)


def test_catalog_search_rejects_invalid_queries() -> None:
    catalog = SyntheticCatalog()
    with pytest.raises(ValueError, match="must be a string"):
        catalog.search(None)
    with pytest.raises(ValueError, match="must be a string"):
        catalog.search(42)
    with pytest.raises(ValueError, match="at most"):
        catalog.search("x" * (MAX_SEARCH_QUERY_LENGTH + 1))


def test_catalog_search_caps_results_at_twenty_items() -> None:
    items = [
        SyntheticCatalogItem(
            item_id=f"T-{index:02d}",
            title=f"Matching article {index}",
            category="Test",
            summary="synthetic",
        )
        for index in range(SEARCH_RESULT_LIMIT + 5)
    ]
    catalog = SyntheticCatalog(items)
    results = catalog.search("matching")
    assert len(results) == SEARCH_RESULT_LIMIT == 20
    assert [item.item_id for item in results] == [
        f"T-{index:02d}" for index in range(20)
    ]


def test_catalog_rejects_non_catalog_items() -> None:
    with pytest.raises(TypeError, match="SyntheticCatalogItem"):
        SyntheticCatalog(items=["not-an-item"])


# ---------------------------------------------------------------------------
# Sessions and application services
# ---------------------------------------------------------------------------


def _make_app(clock_start: float = 1_000.0) -> tuple[DemoApplication, list[float]]:
    clock = [clock_start]
    app = DemoApplication(clock=lambda: clock[0])
    return app, clock


def _login(app: DemoApplication, username: str = "demo_analyst") -> SessionHandle:
    password = dict(DEMO_CREDENTIALS)[username]
    handle = app.login(username, password)
    assert handle is not None
    return handle


def test_login_creates_opaque_session_and_hides_tokens_from_repr() -> None:
    app, _ = _make_app()
    handle = _login(app)
    assert isinstance(handle, SessionHandle)
    assert handle.session.username == "demo_analyst"
    assert len(handle.token) >= 32
    assert handle.session.csrf_token and handle.session.csrf_token != handle.token
    rendered = repr(handle)
    assert handle.token not in rendered
    assert handle.session.csrf_token not in rendered
    assert handle.token != _login(app).token
    assert app.session_count() == 2


def test_login_rejects_invalid_credentials_without_creating_session() -> None:
    app, _ = _make_app()
    assert app.login("demo_analyst", "wrong") is None
    assert app.login("missing", "synthetic-analyst-pass") is None
    assert app.login(None, None) is None
    assert app.session_count() == 0


def test_sessions_require_non_empty_string_tokens_and_expire_on_ttl() -> None:
    app, clock = _make_app(1_000.0)
    handle = _login(app)
    assert app.get_session(handle.token) == handle.session
    assert app.get_session("") is None
    assert app.get_session(None) is None
    assert app.get_session(123) is None
    clock[0] = 1_000.0 + SESSION_TTL_SECONDS - 0.001
    assert app.get_session(handle.token) is not None
    clock[0] = 1_000.0 + SESSION_TTL_SECONDS
    assert app.get_session(handle.token) is None
    assert app.session_count() == 0


def test_session_count_prunes_expired_sessions() -> None:
    app, clock = _make_app(10.0)
    _login(app)
    assert app.session_count() == 1
    clock[0] += SESSION_TTL_SECONDS + 1
    assert app.session_count() == 0


def test_logout_requires_matching_csrf_token_and_revokes_session() -> None:
    app, _ = _make_app()
    handle = _login(app)
    with pytest.raises(CsrfError, match="invalid form token"):
        app.logout(handle.token, csrf_token="wrong")
    with pytest.raises(CsrfError, match="invalid form token"):
        app.logout(handle.token, csrf_token=None)
    assert app.get_session(handle.token) is not None
    assert app.logout(handle.token, csrf_token=handle.session.csrf_token) is True
    assert app.get_session(handle.token) is None
    assert app.logout(handle.token, csrf_token=handle.session.csrf_token) is False


def test_revoke_session_handles_invalid_and_existing_tokens() -> None:
    app, _ = _make_app()
    handle = _login(app)
    assert app.revoke_session(None) is False
    assert app.revoke_session("") is False
    assert app.revoke_session("does-not-exist") is False
    assert app.revoke_session(handle.token) is True
    assert app.revoke_session(handle.token) is False


def test_account_for_token_returns_account_or_none() -> None:
    app, _ = _make_app()
    handle = _login(app)
    account = app.account_for_token(handle.token)
    assert account is not None and account.username == "demo_analyst"
    assert app.account_for_token("missing") is None
    assert app.account_for_token(None) is None


def test_dashboard_data_requires_authentication_and_reports_catalog_count() -> None:
    app, _ = _make_app()
    with pytest.raises(AuthenticationRequiredError, match="Sign in"):
        app.dashboard_data("missing")
    handle = _login(app)
    data = app.dashboard_data(handle.token)
    assert data.account.username == "demo_analyst"
    assert data.catalog_count == 12


def test_update_profile_requires_session_and_csrf() -> None:
    app, _ = _make_app()
    with pytest.raises(AuthenticationRequiredError):
        app.update_profile(
            "missing", csrf_token="token", display_name="Name", bio="bio"
        )
    handle = _login(app)
    with pytest.raises(CsrfError, match="invalid form token"):
        app.update_profile(
            handle.token,
            csrf_token="wrong",
            display_name="Name",
            bio="bio",
        )
    updated = app.update_profile(
        handle.token,
        csrf_token=handle.session.csrf_token,
        display_name="Updated Name",
        bio="Updated bio",
    )
    assert updated.display_name == "Updated Name"
    assert app.account_for_token(handle.token).display_name == "Updated Name"


def test_search_requires_session_and_returns_catalog_results() -> None:
    app, _ = _make_app()
    with pytest.raises(AuthenticationRequiredError):
        app.search("missing", "dashboard")
    handle = _login(app)
    results = app.search(handle.token, "dashboard")
    assert [item.item_id for item in results] == ["KB-002"]
    with pytest.raises(ValueError, match="must be a string"):
        app.search(handle.token, None)


def test_expired_session_is_rejected_by_authenticated_operations() -> None:
    app, clock = _make_app()
    handle = _login(app)
    clock[0] += SESSION_TTL_SECONDS
    with pytest.raises(AuthenticationRequiredError):
        app.dashboard_data(handle.token)
    with pytest.raises(AuthenticationRequiredError):
        app.search(handle.token, "dashboard")
    with pytest.raises(AuthenticationRequiredError):
        app.update_profile(
            handle.token,
            csrf_token=handle.session.csrf_token,
            display_name="Name",
            bio="",
        )


def test_maximum_active_sessions_evicts_oldest_session(monkeypatch) -> None:
    monkeypatch.setattr(demo_data, "PBKDF2_ITERATIONS", 1)
    app = DemoApplication(
        accounts=SyntheticAccountRepository(),
        clock=lambda: 100.0,
    )
    handles = [_login(app) for _ in range(MAX_ACTIVE_SESSIONS + 2)]
    assert app.session_count() == MAX_ACTIVE_SESSIONS
    assert app.get_session(handles[0].token) is None
    assert app.get_session(handles[1].token) is None
    assert app.get_session(handles[-1].token) is not None


def test_demo_application_validates_collaborators_and_clock() -> None:
    with pytest.raises(TypeError, match="SyntheticAccountRepository"):
        DemoApplication(accounts=object())
    with pytest.raises(TypeError, match="SyntheticCatalog"):
        DemoApplication(catalog=object())
    with pytest.raises(TypeError, match="clock"):
        DemoApplication(clock="not-callable")


# ---------------------------------------------------------------------------
# Request instrumentation
# ---------------------------------------------------------------------------


def _valid_observation_kwargs() -> dict[str, object]:
    return {
        "observed_at": "2026-01-02T03:04:05.678Z",
        "route": "login",
        "method": "POST",
        "status_code": 303,
        "duration_ms": 1.5,
    }


def test_utc_now_iso_returns_parseable_utc_millisecond_timestamp() -> None:
    value = utc_now_iso()
    assert value.endswith("Z")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == timezone.utc.utcoffset(None)


def test_request_observation_accepts_valid_values_and_is_frozen() -> None:
    observation = RequestObservation(**_valid_observation_kwargs())
    assert observation.route == "login"
    assert observation.duration_ms == 1.5
    with pytest.raises(FrozenInstanceError):
        observation.route = "home"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("observed_at", "", "observed_at"),
        ("observed_at", None, "observed_at"),
        ("observed_at", "not-a-date", "observed_at"),
        ("observed_at", "2026-01-02T03:04:05", "observed_at"),
        ("observed_at", "2026-01-02T03:04:05+05:30", "observed_at"),
        ("route", "raw/path", "route"),
        ("route", "", "route"),
        ("method", "get", "method"),
        ("method", "TRACE", "method"),
        ("status_code", True, "status_code"),
        ("status_code", 99, "status_code"),
        ("status_code", 600, "status_code"),
        ("status_code", "200", "status_code"),
        ("duration_ms", True, "duration_ms"),
        ("duration_ms", -0.1, "duration_ms"),
        ("duration_ms", math.nan, "duration_ms"),
        ("duration_ms", math.inf, "duration_ms"),
        ("duration_ms", "1.0", "duration_ms"),
    ],
)
def test_request_observation_rejects_invalid_fields(
    field: str, value: object, message: str
) -> None:
    kwargs = _valid_observation_kwargs()
    kwargs[field] = value
    with pytest.raises(ValueError, match=message):
        RequestObservation(**kwargs)


@pytest.mark.parametrize("max_observations", [0, -1, True, 1.5, "5"])
def test_instrumentation_validates_max_observations(max_observations: object) -> None:
    with pytest.raises(ValueError, match="max_observations"):
        RequestInstrumentation(max_observations=max_observations)  # type: ignore[arg-type]


def test_instrumentation_validates_clock() -> None:
    with pytest.raises(TypeError, match="clock"):
        RequestInstrumentation(clock="not-callable")  # type: ignore[arg-type]


def test_instrumentation_records_observations_with_clock_and_bounds_history() -> None:
    timestamps = iter(
        [
            "2026-01-02T03:04:05.000Z",
            "2026-01-02T03:04:05.001Z",
            "2026-01-02T03:04:05.002Z",
            "2026-01-02T03:04:05.003Z",
        ]
    )
    instrumentation = RequestInstrumentation(
        max_observations=2,
        clock=lambda: next(timestamps),
    )
    recorded = [
        instrumentation.record(
            route="home",
            method="GET",
            status_code=200,
            duration_ms=index,
        )
        for index in range(4)
    ]
    observations = instrumentation.observations()
    assert len(instrumentation) == 2
    assert observations == (recorded[2], recorded[3])
    assert isinstance(observations, tuple)
    assert [item.observed_at for item in observations] == [
        "2026-01-02T03:04:05.002Z",
        "2026-01-02T03:04:05.003Z",
    ]
    assert [item.duration_ms for item in observations] == [2.0, 3.0]


def test_instrumentation_rejects_invalid_record_without_storing() -> None:
    instrumentation = RequestInstrumentation()
    with pytest.raises(ValueError, match="duration_ms"):
        instrumentation.record(
            route="home", method="GET", status_code=200, duration_ms=True
        )
    with pytest.raises(ValueError, match="route"):
        instrumentation.record(
            route="secret-path", method="GET", status_code=200, duration_ms=1.0
        )
    with pytest.raises(ValueError, match="status_code"):
        instrumentation.record(
            route="home", method="GET", status_code=700, duration_ms=1.0
        )
    assert len(instrumentation) == 0


def test_instrumentation_subscribers_receive_observations_and_errors_are_isolated() -> None:
    instrumentation = RequestInstrumentation()
    received: list[RequestObservation] = []

    def failing(observation: RequestObservation) -> None:
        received.append(observation)
        raise RuntimeError("observer failure")

    def healthy(observation: RequestObservation) -> None:
        received.append(observation)

    unsubscribe_failing = instrumentation.subscribe(failing)
    unsubscribe_healthy = instrumentation.subscribe(healthy)
    observation = instrumentation.record(
        route="search", method="GET", status_code=200, duration_ms=2.5
    )
    assert received == [observation, observation]
    unsubscribe_failing()
    unsubscribe_failing()
    received.clear()
    instrumentation.record(
        route="dashboard", method="GET", status_code=200, duration_ms=1.0
    )
    assert len(received) == 1
    assert received[0].route == "dashboard"
    unsubscribe_healthy()


def test_instrumentation_subscribe_requires_callable_and_clear_empties_history() -> None:
    instrumentation = RequestInstrumentation()
    with pytest.raises(TypeError, match="observer"):
        instrumentation.subscribe("not-callable")  # type: ignore[arg-type]
    instrumentation.record(route="home", method="GET", status_code=200, duration_ms=0)
    assert len(instrumentation) == 1
    instrumentation.clear()
    assert instrumentation.observations() == ()
    assert len(instrumentation) == 0


def test_instrumentation_constants_are_bounded_allowed_sets() -> None:
    assert {"home", "login", "logout", "dashboard", "profile", "search"} <= set(
        ALLOWED_ROUTE_LABELS
    )
    assert {"not_found", "method_not_allowed", "server_error"} <= set(
        ALLOWED_ROUTE_LABELS
    )
    assert {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"} == set(
        ALLOWED_METHODS
    )


# ---------------------------------------------------------------------------
# Server-rendered HTML views
# ---------------------------------------------------------------------------


def _sample_account(**overrides: str) -> SyntheticAccount:
    values = {
        "account_id": "DEMO-9",
        "username": "demo_user",
        "display_name": "Demo User",
        "role": "Analyst",
        "team": "Demo Team",
        "email": "demo@example.invalid",
        "bio": "Synthetic bio",
    }
    values.update(overrides)
    return SyntheticAccount(**values)


def test_login_page_escapes_input_and_messages_and_has_labeled_fields() -> None:
    html = render_login_page(
        username='"><script>alert(1)</script>',
        error="<b>Bad</b>",
        notice="<i>Hello</i>",
    )
    assert "<script>" not in html
    assert "<b>Bad</b>" not in html
    assert "<i>Hello</i>" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;b&gt;Bad&lt;/b&gt;" in html
    assert 'for="username"' in html and 'id="username"' in html
    assert 'for="password"' in html and 'type="password"' in html
    assert 'action="/login"' in html and 'method="post"' in html


def test_dashboard_page_escapes_account_values_and_renders_nav() -> None:
    account = _sample_account(
        display_name="<strong>Bad</strong>", role="Role <x>"
    )
    html = render_dashboard_page(account, 12, '"><script>csrf')
    assert "<strong>Bad</strong>" not in html
    assert "Role <x>" not in html
    assert '"><script>csrf' not in html
    assert "&lt;strong&gt;Bad&lt;/strong&gt;" in html
    assert "&lt;x&gt;" in html
    assert 'href="/dashboard"' in html
    assert 'href="/search"' in html
    assert 'href="/profile"' in html
    assert 'action="/logout"' in html
    assert "<dt>Synthetic articles</dt><dd>12</dd>" in html


def test_profile_page_escapes_values_and_supports_messages() -> None:
    account = _sample_account(bio="</textarea><script>alert(1)</script>")
    html = render_profile_page(
        account,
        "csrf-token",
        display_name='"><script>name',
        bio="</textarea><script>alert(1)</script>",
        error="<b>Error</b>",
        success="<i>Saved</i>",
    )
    assert "<script>" not in html
    assert "<b>Error</b>" not in html
    assert "<i>Saved</i>" not in html
    assert "&lt;/textarea&gt;&lt;script&gt;" in html
    assert "&quot;&gt;&lt;script&gt;name" in html
    assert "&lt;b&gt;Error&lt;/b&gt;" in html
    assert 'action="/profile"' in html
    assert 'name="csrf_token" value="csrf-token"' in html
    assert f'maxlength="{MAX_DISPLAY_NAME_LENGTH}"' in html
    assert f'maxlength="{MAX_BIO_LENGTH}"' in html


def test_profile_page_defaults_to_stored_account_values() -> None:
    account = _sample_account(display_name="Stored Name", bio="Stored bio")
    html = render_profile_page(account, "token")
    assert 'value="Stored Name"' in html
    assert ">Stored bio</textarea>" in html
    assert "DEMO-9" in html


def test_search_page_renders_escaped_results_empty_state_and_errors() -> None:
    account = _sample_account()
    item = SyntheticCatalogItem(
        item_id="KB-X",
        title="<script>title</script>",
        category="<b>Cat</b>",
        summary="<i>summary</i>",
    )
    results_html = render_search_page(
        account,
        "csrf",
        query='"><script>query</script>',
        results=(item,),
    )
    assert "<script>" not in results_html
    assert "<b>Cat</b>" not in results_html
    assert "<i>summary</i>" not in results_html
    assert "&lt;script&gt;title&lt;/script&gt;" in results_html
    assert "&lt;b&gt;Cat&lt;/b&gt;" in results_html
    assert "&quot;&gt;&lt;script&gt;query&lt;/script&gt;" in results_html
    assert f'maxlength="{MAX_SEARCH_QUERY_LENGTH}"' in results_html

    empty_html = render_search_page(account, "csrf", query="none", results=())
    assert "No synthetic articles matched your search." in empty_html

    error_html = render_search_page(
        account, "csrf", query="bad", error="<script>err</script>"
    )
    assert "<script>err</script>" not in error_html
    assert "&lt;script&gt;err&lt;/script&gt;" in error_html
    assert 'class="results"' not in error_html


def test_not_found_and_error_pages_escape_content_and_are_self_contained() -> None:
    not_found = render_not_found_page()
    assert "Page not found" in not_found
    assert 'href="/dashboard"' in not_found

    error = render_error_page("<script>title</script>", "<b>message</b>")
    assert "<script>title</script>" not in error
    assert "<b>message</b>" not in error
    assert "&lt;script&gt;title&lt;/script&gt;" in error
    assert "&lt;b&gt;message&lt;/b&gt;" in error
    assert 'href="/"' in error


# ---------------------------------------------------------------------------
# Local-only HTTP server integration
# ---------------------------------------------------------------------------


class _DemoServerFixture:
    def __init__(
        self,
        server,
        application: DemoApplication,
        instrumentation: RequestInstrumentation,
        thread: threading.Thread,
    ) -> None:
        self.server = server
        self.application = application
        self.instrumentation = instrumentation
        self.thread = thread
        self.port = server.server_address[1]

    def request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], str]:
        if isinstance(body, str):
            body = body.encode("utf-8")
        request_headers = dict(headers or {})
        if body is not None:
            request_headers.setdefault(
                "Content-Type", "application/x-www-form-urlencoded"
            )
        before_count = len(self.instrumentation)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=body, headers=request_headers)
            response = connection.getresponse()
            payload = response.read().decode("utf-8")
            response_headers = {
                name.lower(): value for name, value in response.getheaders()
            }
        finally:
            connection.close()
        deadline = time.monotonic() + 2.0
        while (
            len(self.instrumentation) <= before_count
            and time.monotonic() < deadline
        ):
            time.sleep(0.001)
        return response.status, response_headers, payload

    def login(
        self,
        username: str = "demo_analyst",
        password: str | None = None,
    ) -> str:
        if password is None:
            password = dict(DEMO_CREDENTIALS)[username]
        status, headers, _ = self.request(
            "POST",
            "/login",
            body=urlencode({"username": username, "password": password}),
        )
        assert status == 303
        cookie = headers["set-cookie"].split(";", 1)[0]
        assert cookie.startswith(f"{SESSION_COOKIE_NAME}=")
        return cookie

    def csrf_for(self, cookie: str) -> str:
        status, _, body = self.request(
            "GET", "/dashboard", headers={"Cookie": cookie}
        )
        assert status == 200
        match = re.search(r'name="csrf_token" value="([^"]+)"', body)
        assert match is not None
        return match.group(1)


@pytest.fixture
def demo_server():
    application = DemoApplication()
    instrumentation = RequestInstrumentation()
    server = create_demo_server(
        "127.0.0.1",
        0,
        application=application,
        instrumentation=instrumentation,
    )
    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.01},
        daemon=True,
    )
    thread.start()
    fixture = _DemoServerFixture(server, application, instrumentation, thread)
    try:
        yield fixture
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_create_demo_server_only_allows_local_hosts_and_valid_ports() -> None:
    for host in ("0.0.0.0", "192.168.1.10", "example.com", ""):
        with pytest.raises(ValueError, match="loopback"):
            create_demo_server(host, 0)
    for port in (-1, 65536, True, "8765"):
        with pytest.raises(ValueError, match="port"):
            create_demo_server("127.0.0.1", port)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="DemoApplication"):
        create_demo_server("127.0.0.1", 0, application=object())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="RequestInstrumentation"):
        create_demo_server("127.0.0.1", 0, instrumentation=object())  # type: ignore[arg-type]

    server = create_demo_server("localhost", 0)
    try:
        assert server.server_address[0] in ("127.0.0.1", "::1")
    finally:
        server.server_close()


def test_route_table_covers_expected_workflows() -> None:
    assert ROUTES == {
        "/": {"GET": "home"},
        "/login": {"GET": "login", "POST": "login"},
        "/logout": {"POST": "logout"},
        "/dashboard": {"GET": "dashboard"},
        "/profile": {"GET": "profile", "POST": "profile"},
        "/search": {"GET": "search"},
    }
    assert (DEFAULT_DEMO_HOST, DEFAULT_DEMO_PORT) == ("127.0.0.1", 8765)


def test_home_page_is_public_login_and_authenticated_home_shows_dashboard(
    demo_server: _DemoServerFixture,
) -> None:
    status, headers, body = demo_server.request("GET", "/")
    assert status == 200
    assert "Sign in" in body
    assert headers["content-type"] == "text/html; charset=utf-8"
    assert headers["cache-control"] == "no-store"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in headers["content-security-policy"]

    cookie = demo_server.login()
    status, _, body = demo_server.request("GET", "/", headers={"Cookie": cookie})
    assert status == 200
    assert "Welcome, <strong>Demo Analyst</strong>." in body
    assert "<dt>Synthetic articles</dt><dd>12</dd>" in body


def test_protected_pages_redirect_to_login_when_unauthenticated(
    demo_server: _DemoServerFixture,
) -> None:
    for path in ("/dashboard", "/profile", "/search?q=dashboard"):
        status, headers, body = demo_server.request("GET", path)
        assert status == 303
        assert headers["location"] == "/login"
        assert body == ""


def test_get_login_redirects_authenticated_users_to_dashboard(
    demo_server: _DemoServerFixture,
) -> None:
    cookie = demo_server.login()
    status, headers, _ = demo_server.request(
        "GET", "/login", headers={"Cookie": cookie}
    )
    assert status == 303
    assert headers["location"] == "/dashboard"


def test_login_rejects_bad_credentials_with_generic_error_and_no_cookie(
    demo_server: _DemoServerFixture,
) -> None:
    status, headers, body = demo_server.request(
        "POST",
        "/login",
        body=urlencode({"username": "demo_analyst", "password": "wrong"}),
    )
    assert status == 401
    assert "Invalid username or password." in body
    assert "set-cookie" not in headers
    assert 'value="demo_analyst"' in body
    assert "wrong" not in body
    assert demo_server.application.session_count() == 0


def test_login_success_sets_httponly_session_cookie_and_redirects(
    demo_server: _DemoServerFixture,
) -> None:
    status, headers, body = demo_server.request(
        "POST",
        "/login",
        body=urlencode(
            {
                "username": "demo_qa",
                "password": dict(DEMO_CREDENTIALS)["demo_qa"],
            }
        ),
    )
    assert status == 303
    assert headers["location"] == "/dashboard"
    assert body == ""
    set_cookie = headers["set-cookie"]
    assert set_cookie.startswith(f"{SESSION_COOKIE_NAME}=")
    assert "HttpOnly" in set_cookie
    assert "SameSite=Lax" in set_cookie
    assert "Path=/" in set_cookie
    assert f"Max-Age={int(SESSION_TTL_SECONDS)}" in set_cookie
    assert headers["cache-control"] == "no-store"


def test_login_revokes_previous_session_cookie_and_supports_relogin(
    demo_server: _DemoServerFixture,
) -> None:
    first_cookie = demo_server.login("demo_analyst")
    status, headers, _ = demo_server.request(
        "POST",
        "/login",
        headers={"Cookie": first_cookie},
        body=urlencode(
            {
                "username": "demo_manager",
                "password": dict(DEMO_CREDENTIALS)["demo_manager"],
            }
        ),
    )
    assert status == 303
    second_cookie = headers["set-cookie"].split(";", 1)[0]
    assert first_cookie != second_cookie
    assert (
        demo_server.request("GET", "/dashboard", headers={"Cookie": first_cookie})[0]
        == 303
    )
    status, _, body = demo_server.request(
        "GET", "/dashboard", headers={"Cookie": second_cookie}
    )
    assert status == 200
    assert "Welcome, <strong>Demo Manager</strong>." in body


def test_dashboard_workflow_and_profile_update(
    demo_server: _DemoServerFixture,
) -> None:
    cookie = demo_server.login("demo_analyst")
    csrf = demo_server.csrf_for(cookie)
    status, headers, body = demo_server.request(
        "GET", "/profile", headers={"Cookie": cookie}
    )
    assert status == 200
    assert "Synthetic demo profile" in body
    assert headers["cache-control"] == "no-store"

    status, _, body = demo_server.request(
        "POST",
        "/profile",
        headers={"Cookie": cookie},
        body=urlencode(
            {
                "csrf_token": csrf,
                "display_name": "  New Analyst Name  ",
                "bio": "  Updated synthetic bio.  ",
            }
        ),
    )
    assert status == 200
    assert "Profile saved." in body
    assert 'value="New Analyst Name"' in body
    assert ">Updated synthetic bio.</textarea>" in body
    account = demo_server.application.accounts.get("demo_analyst")
    assert account is not None
    assert account.display_name == "New Analyst Name"
    assert account.bio == "Updated synthetic bio."
    assert (
        demo_server.request("GET", "/profile", headers={"Cookie": cookie})[2].find(
            "New Analyst Name"
        )
        != -1
    )


def test_profile_post_rejects_invalid_csrf_and_invalid_values(
    demo_server: _DemoServerFixture,
) -> None:
    cookie = demo_server.login()
    csrf = demo_server.csrf_for(cookie)
    status, _, body = demo_server.request(
        "POST",
        "/profile",
        headers={"Cookie": cookie},
        body=urlencode(
            {
                "csrf_token": "wrong-token",
                "display_name": "Changed",
                "bio": "Changed",
            }
        ),
    )
    assert status == 400
    assert "Profile update rejected: invalid form token" in body
    assert 'value="Changed"' in body
    account = demo_server.application.accounts.get("demo_analyst")
    assert account is not None and account.display_name == "Demo Analyst"

    status, _, body = demo_server.request(
        "POST",
        "/profile",
        headers={"Cookie": cookie},
        body=urlencode({"csrf_token": csrf, "display_name": "   ", "bio": "bio"}),
    )
    assert status == 400
    assert "Display name must not be empty" in body
    account = demo_server.application.accounts.get("demo_analyst")
    assert account is not None and account.display_name == "Demo Analyst"


def test_profile_post_requires_authentication_and_escapes_invalid_values(
    demo_server: _DemoServerFixture,
) -> None:
    status, headers, _ = demo_server.request(
        "POST", "/profile", body=urlencode({"display_name": "x", "bio": "y"})
    )
    assert status == 303
    assert headers["location"] == "/login"

    cookie = demo_server.login()
    csrf = demo_server.csrf_for(cookie)
    invalid_name = "<script>alert(1)</script>" + "x" * MAX_DISPLAY_NAME_LENGTH
    status, _, body = demo_server.request(
        "POST",
        "/profile",
        headers={"Cookie": cookie},
        body=urlencode(
            {
                "csrf_token": csrf,
                "display_name": invalid_name,
                "bio": "bio",
            }
        ),
    )
    assert status == 400
    assert "Display name must be at most" in body
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body


def test_search_workflow_returns_results_empty_state_and_escapes_queries(
    demo_server: _DemoServerFixture,
) -> None:
    cookie = demo_server.login("demo_qa")
    status, _, body = demo_server.request(
        "GET", "/search", headers={"Cookie": cookie}
    )
    assert status == 200
    assert "Search synthetic knowledge base" in body
    assert 'class="results"' not in body

    status, _, body = demo_server.request(
        "GET",
        "/search?" + urlencode({"q": "privacy"}),
        headers={"Cookie": cookie},
    )
    assert status == 200
    assert "Demo session privacy basics" in body
    assert "Demo data retention reminder" in body

    status, _, body = demo_server.request(
        "GET",
        "/search?" + urlencode({"q": "no-such-article"}),
        headers={"Cookie": cookie},
    )
    assert status == 200
    assert "No synthetic articles matched your search." in body

    status, _, body = demo_server.request(
        "GET",
        "/search?" + urlencode({"q": "<script>alert(1)</script>"}),
        headers={"Cookie": cookie},
    )
    assert status == 200
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "No synthetic articles matched your search." in body

    status, _, body = demo_server.request(
        "GET",
        "/search?" + urlencode({"q": "x" * (MAX_SEARCH_QUERY_LENGTH + 1)}),
        headers={"Cookie": cookie},
    )
    assert status == 400
    assert "Search query must be at most" in body


def test_logout_requires_csrf_and_clears_cookie_and_session(
    demo_server: _DemoServerFixture,
) -> None:
    cookie = demo_server.login()
    csrf = demo_server.csrf_for(cookie)
    status, _, body = demo_server.request(
        "POST",
        "/logout",
        headers={"Cookie": cookie},
        body=urlencode({"csrf_token": "wrong"}),
    )
    assert status == 400
    assert "Request rejected" in body
    assert (
        demo_server.request("GET", "/dashboard", headers={"Cookie": cookie})[0]
        == 200
    )

    status, headers, body = demo_server.request(
        "POST",
        "/logout",
        headers={"Cookie": cookie},
        body=urlencode({"csrf_token": csrf}),
    )
    assert status == 303
    assert headers["location"] == "/login"
    assert "Max-Age=0" in headers["set-cookie"]
    assert body == ""
    assert (
        demo_server.request("GET", "/dashboard", headers={"Cookie": cookie})[0]
        == 303
    )
    assert demo_server.application.session_count() == 0


def test_logout_without_session_redirects_and_clears_cookie(
    demo_server: _DemoServerFixture,
) -> None:
    status, headers, _ = demo_server.request("POST", "/logout", body="")
    assert status == 303
    assert headers["location"] == "/login"
    assert "Max-Age=0" in headers["set-cookie"]


def test_unknown_paths_return_404_and_invalid_methods_return_405_with_allow(
    demo_server: _DemoServerFixture,
) -> None:
    status, _, body = demo_server.request("GET", "/missing")
    assert status == 404
    assert "Page not found" in body

    status, headers, body = demo_server.request("POST", "/dashboard")
    assert status == 405
    assert headers["allow"] == "GET"
    assert "Method not allowed" in body

    status, headers, _ = demo_server.request("DELETE", "/login")
    assert status == 405
    assert headers["allow"] == "GET, POST"

    status, headers, body = demo_server.request("HEAD", "/")
    assert status == 405
    assert headers["allow"] == "GET"
    assert body == ""


def test_bad_forms_return_400_without_crashing_or_sensitive_details(
    demo_server: _DemoServerFixture,
) -> None:
    status, _, body = demo_server.request(
        "POST",
        "/login",
        body=b"\xff\xfe",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 400
    assert "Bad request" in body

    status, _, body = demo_server.request(
        "POST",
        "/login",
        body=b"a" * (MAX_FORM_BYTES + 1),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 400
    assert "Bad request" in body

    connection = http.client.HTTPConnection("127.0.0.1", demo_server.port, timeout=10)
    try:
        connection.putrequest("POST", "/login")
        connection.putheader("Content-Length", "not-a-number")
        connection.endheaders()
        response = connection.getresponse()
        body = response.read().decode("utf-8")
        assert response.status == 400
        assert "Bad request" in body
    finally:
        connection.close()


def test_post_without_content_length_is_treated_as_empty_form(
    demo_server: _DemoServerFixture,
) -> None:
    connection = http.client.HTTPConnection("127.0.0.1", demo_server.port, timeout=10)
    try:
        connection.putrequest("POST", "/login")
        connection.endheaders()
        response = connection.getresponse()
        body = response.read().decode("utf-8")
        assert response.status == 401
        assert "Invalid username or password." in body
    finally:
        connection.close()


def test_server_error_returns_safe_generic_page_and_records_server_error(
    demo_server: _DemoServerFixture, monkeypatch
) -> None:
    cookie = demo_server.login()

    def explode(token: object) -> None:
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(demo_server.application, "dashboard_data", explode)
    status, _, body = demo_server.request(
        "GET", "/dashboard", headers={"Cookie": cookie}
    )
    assert status == 500
    assert "Something went wrong" in body
    assert "secret internal detail" not in body
    observation = demo_server.instrumentation.observations()[-1]
    assert observation.route == "server_error"
    assert observation.method == "GET"
    assert observation.status_code == 500
    assert observation.duration_ms >= 0


def test_instrumentation_records_only_safe_request_metadata(
    demo_server: _DemoServerFixture,
) -> None:
    username = "demo_analyst"
    password = dict(DEMO_CREDENTIALS)[username]
    secret_bio = "Unique-Synthetic-Bio-Text"
    secret_query = "privacy"

    demo_server.request("GET", "/")
    cookie = demo_server.login(username, password)
    token = cookie.split("=", 1)[1]
    csrf = demo_server.csrf_for(cookie)
    demo_server.request(
        "POST",
        "/profile",
        headers={"Cookie": cookie},
        body=urlencode(
            {"csrf_token": csrf, "display_name": "Safe Name", "bio": secret_bio}
        ),
    )
    demo_server.request(
        "GET",
        "/search?" + urlencode({"q": secret_query}),
        headers={"Cookie": cookie},
    )
    demo_server.request(
        "POST",
        "/logout",
        headers={"Cookie": cookie},
        body=urlencode({"csrf_token": csrf}),
    )
    demo_server.request("GET", "/missing")
    demo_server.request("DELETE", "/dashboard")

    observations = demo_server.instrumentation.observations()
    summary = [
        (item.route, item.method, item.status_code) for item in observations
    ]
    assert summary == [
        ("home", "GET", 200),
        ("login", "POST", 303),
        ("dashboard", "GET", 200),
        ("profile", "POST", 200),
        ("search", "GET", 200),
        ("logout", "POST", 303),
        ("not_found", "GET", 404),
        ("method_not_allowed", "DELETE", 405),
    ]
    expected_fields = {
        "observed_at",
        "route",
        "method",
        "status_code",
        "duration_ms",
    }
    assert all(set(asdict(item)) == expected_fields for item in observations)
    assert all(
        item.duration_ms >= 0
        and isinstance(item.status_code, int)
        and not isinstance(item.status_code, bool)
        for item in observations
    )
    rendered = repr(observations)
    for sensitive in (
        username,
        password,
        token,
        csrf,
        secret_bio,
        secret_query,
        "Safe Name",
        "demo_session",
        "@example.invalid",
    ):
        assert sensitive not in rendered


def test_bad_form_requests_are_recorded_with_route_label_and_400(
    demo_server: _DemoServerFixture,
) -> None:
    demo_server.request(
        "POST",
        "/login",
        body=b"\xff",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    observation = demo_server.instrumentation.observations()[-1]
    assert observation.route == "login"
    assert observation.status_code == 400
    assert observation.method == "POST"


# ---------------------------------------------------------------------------
# CLI and architectural independence
# ---------------------------------------------------------------------------


def test_cli_main_uses_defaults_and_custom_local_arguments(monkeypatch) -> None:
    calls: list[tuple[str, int]] = []

    def fake_run(host: str, port: int) -> None:
        calls.append((host, port))

    monkeypatch.setattr(demo_cli, "run_demo_server", fake_run)
    assert demo_cli.main([]) == 0
    assert demo_cli.main(["--host", "localhost", "--port", "9001"]) == 0
    assert calls == [
        (DEFAULT_DEMO_HOST, DEFAULT_DEMO_PORT),
        ("localhost", 9001),
    ]


def test_cli_main_rejects_non_local_host_and_bad_port() -> None:
    with pytest.raises(SystemExit):
        demo_cli.main(["--host", "0.0.0.0"])
    with pytest.raises(SystemExit):
        demo_cli.main(["--port", "not-a-port"])


def test_demo_app_source_is_independent_from_sentinel_lens_layers() -> None:
    sources = {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(DEMO_SOURCE_DIR.glob("*.py"))
    }
    assert set(sources) == {
        "__init__.py",
        "__main__.py",
        "data.py",
        "instrumentation.py",
        "server.py",
        "state.py",
        "views.py",
    }
    for name, source in sources.items():
        assert "sqlite3" not in source, name
        assert "streamlit" not in source, name
        for forbidden in (
            "src.data",
            "src.dashboard",
            "src.models",
            "src.evaluation",
            "src.llm",
            "src.features",
        ):
            assert forbidden not in source, (name, forbidden)
        assert "open(" not in source, name

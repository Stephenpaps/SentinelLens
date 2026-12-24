"""Local-only standard-library HTTP server for the synthetic demo application."""

from __future__ import annotations

from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from src.demo_app.instrumentation import RequestInstrumentation
from src.demo_app.state import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    AuthenticationRequiredError,
    CsrfError,
    DemoApplication,
    DemoSession,
)
from src.demo_app.views import (
    render_dashboard_page,
    render_error_page,
    render_login_page,
    render_not_found_page,
    render_profile_page,
    render_search_page,
)

DEFAULT_DEMO_HOST = "127.0.0.1"
DEFAULT_DEMO_PORT = 8765
LOCAL_BIND_HOSTS = frozenset({"127.0.0.1", "localhost"})
MAX_FORM_BYTES = 16_384
MAX_FORM_FIELDS = 20
MAX_QUERY_FIELDS = 10

ROUTES: dict[str, dict[str, str]] = {
    "/": {"GET": "home"},
    "/login": {"GET": "login", "POST": "login"},
    "/logout": {"POST": "logout"},
    "/dashboard": {"GET": "dashboard"},
    "/profile": {"GET": "profile", "POST": "profile"},
    "/search": {"GET": "search"},
}


class _BadRequestError(Exception):
    def __init__(self, route_label: str) -> None:
        super().__init__("Bad request")
        self.route_label = route_label


class DemoHTTPServer(ThreadingHTTPServer):
    """Threaded local server carrying independent demo state and instrumentation."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        *,
        application: DemoApplication,
        instrumentation: RequestInstrumentation,
    ) -> None:
        self.application = application
        self.instrumentation = instrumentation
        super().__init__(server_address, handler)


class DemoRequestHandler(BaseHTTPRequestHandler):
    """Route local demo requests and record only privacy-safe observations."""

    server_version = "SentinelLensDemo"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def version_string(self) -> str:
        return self.server_version

    def log_message(self, format: str, *args: object) -> None:
        return None

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def do_OPTIONS(self) -> None:
        self._dispatch("OPTIONS")

    def do_HEAD(self) -> None:
        self._dispatch("HEAD")

    @property
    def app(self) -> DemoApplication:
        return self.server.application  # type: ignore[attr-defined]

    @property
    def instrumentation(self) -> RequestInstrumentation:
        return self.server.instrumentation  # type: ignore[attr-defined]

    def _dispatch(self, method: str) -> None:
        started = perf_counter()
        route_label = "server_error"
        status = 500
        try:
            route_label, status = self._handle_request(method)
        except _BadRequestError as error:
            route_label = error.route_label
            status = 400
            self._send_html(
                400,
                render_error_page(
                    "Bad request",
                    "That request could not be read as a valid demo form.",
                ),
            )
        except Exception:
            route_label = "server_error"
            status = 500
            try:
                self._send_html(500, render_error_page())
            except Exception:
                pass
        finally:
            duration_ms = (perf_counter() - started) * 1000.0
            try:
                self.instrumentation.record(
                    route=route_label,
                    method=self.command,
                    status_code=status,
                    duration_ms=duration_ms,
                )
            except Exception:
                pass

    def _handle_request(self, method: str) -> tuple[str, int]:
        split = urlsplit(self.path)
        path = split.path
        if path not in ROUTES:
            self._send_html(404, render_not_found_page())
            return "not_found", 404
        allowed = ROUTES[path]
        if method not in allowed:
            self._send_html(
                405,
                render_error_page(
                    "Method not allowed",
                    "That HTTP method is not allowed for this demo page.",
                ),
                extra_headers={"Allow": ", ".join(sorted(allowed))},
            )
            return "method_not_allowed", 405
        route_label = allowed[method]
        return route_label, self._route(route_label, method, split)

    def _route(self, route_label: str, method: str, split: object) -> int:
        if route_label == "home":
            return self._get_home()
        if route_label == "login":
            if method == "POST":
                return self._post_login()
            return self._get_login()
        if route_label == "logout":
            return self._post_logout()
        if route_label == "dashboard":
            return self._get_dashboard()
        if route_label == "profile":
            if method == "POST":
                return self._post_profile()
            return self._get_profile()
        if route_label == "search":
            return self._get_search(split)
        raise RuntimeError("Unknown demo route")

    def _session_token(self) -> str | None:
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(raw)
        except CookieError:
            return None
        morsel = cookie.get(SESSION_COOKIE_NAME)
        return morsel.value if morsel is not None and morsel.value else None

    def _session_account(self) -> tuple[str, DemoSession, object] | None:
        token = self._session_token()
        if token is None:
            return None
        session = self.app.get_session(token)
        if session is None:
            return None
        account = self.app.accounts.get(session.username)
        if account is None:
            return None
        return token, session, account

    @staticmethod
    def _cookie(token: str, max_age: int) -> str:
        return (
            f"{SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; "
            f"SameSite=Lax; Max-Age={max_age}"
        )

    @staticmethod
    def _clear_cookie() -> str:
        return (
            f"{SESSION_COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        )

    def _security_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; "
            "form-action 'self'; base-uri 'none'",
        )

    def _send_html(
        self,
        status: int,
        html: str,
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.close_connection = True
        self._security_headers()
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _redirect(
        self,
        location: str,
        *,
        set_cookie: str | None = None,
    ) -> int:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.close_connection = True
        self._security_headers()
        if set_cookie is not None:
            self.send_header("Set-Cookie", set_cookie)
        self.end_headers()
        return 303

    def _read_form(self, route_label: str) -> dict[str, str]:
        header = self.headers.get("Content-Length")
        if header is None:
            return {}
        try:
            length = int(header)
        except ValueError as error:
            raise _BadRequestError(route_label) from error
        if length < 0 or length > MAX_FORM_BYTES:
            raise _BadRequestError(route_label)
        raw = self.rfile.read(length)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise _BadRequestError(route_label) from error
        try:
            parsed = parse_qs(
                text,
                keep_blank_values=True,
                max_num_fields=MAX_FORM_FIELDS,
            )
        except ValueError as error:
            raise _BadRequestError(route_label) from error
        return {key: values[-1] for key, values in parsed.items() if values}

    def _query_value(self, split: object, name: str, route_label: str) -> str:
        query = getattr(split, "query", "")
        try:
            parsed = parse_qs(
                query,
                keep_blank_values=True,
                max_num_fields=MAX_QUERY_FIELDS,
            )
        except ValueError as error:
            raise _BadRequestError(route_label) from error
        values = parsed.get(name)
        return values[-1] if values else ""

    def _get_home(self) -> int:
        authenticated = self._session_account()
        if authenticated is None:
            self._send_html(200, render_login_page())
            return 200
        _, session, account = authenticated
        data = self.app.dashboard_data(self._session_token())
        self._send_html(
            200,
            render_dashboard_page(
                account,
                data.catalog_count,
                session.csrf_token,
            ),
        )
        return 200

    def _get_login(self) -> int:
        authenticated = self._session_account()
        if authenticated is not None:
            return self._redirect("/dashboard")
        self._send_html(200, render_login_page())
        return 200

    def _post_login(self) -> int:
        form = self._read_form("login")
        username = form.get("username", "")
        password = form.get("password", "")
        old_token = self._session_token()
        handle = self.app.login(username, password)
        if handle is None:
            self._send_html(
                401,
                render_login_page(
                    username=username[:60],
                    error="Invalid username or password.",
                ),
            )
            return 401
        if old_token is not None:
            self.app.revoke_session(old_token)
        self._redirect(
            "/dashboard",
            set_cookie=self._cookie(handle.token, int(SESSION_TTL_SECONDS)),
        )
        return 303

    def _get_dashboard(self) -> int:
        authenticated = self._session_account()
        if authenticated is None:
            return self._redirect("/login")
        _, session, account = authenticated
        data = self.app.dashboard_data(self._session_token())
        self._send_html(
            200,
            render_dashboard_page(account, data.catalog_count, session.csrf_token),
        )
        return 200

    def _get_profile(self) -> int:
        authenticated = self._session_account()
        if authenticated is None:
            return self._redirect("/login")
        _, session, account = authenticated
        self._send_html(
            200,
            render_profile_page(account, session.csrf_token),
        )
        return 200

    def _post_profile(self) -> int:
        token = self._session_token()
        session = self.app.get_session(token)
        account = self.app.accounts.get(session.username) if session else None
        if token is None or session is None or account is None:
            return self._redirect("/login")
        form = self._read_form("profile")
        display_name = form.get("display_name", "")
        bio = form.get("bio", "")
        try:
            updated = self.app.update_profile(
                token,
                csrf_token=form.get("csrf_token"),
                display_name=display_name,
                bio=bio,
            )
        except AuthenticationRequiredError:
            return self._redirect("/login")
        except (CsrfError, ValueError) as error:
            shown_name = display_name[:80]
            shown_bio = bio[:300]
            self._send_html(
                400,
                render_profile_page(
                    account,
                    session.csrf_token,
                    display_name=shown_name,
                    bio=shown_bio,
                    error=str(error),
                ),
            )
            return 400
        self._send_html(
            200,
            render_profile_page(
                updated,
                session.csrf_token,
                success="Profile saved.",
            ),
        )
        return 200

    def _get_search(self, split: object) -> int:
        token = self._session_token()
        session = self.app.get_session(token)
        account = self.app.accounts.get(session.username) if session else None
        if token is None or session is None or account is None:
            return self._redirect("/login")
        query = self._query_value(split, "q", "search")
        if not query.strip():
            self._send_html(
                200,
                render_search_page(account, session.csrf_token, query=""),
            )
            return 200
        try:
            results = self.app.search(token, query)
        except (AuthenticationRequiredError, ValueError) as error:
            message = (
                str(error)
                if isinstance(error, ValueError)
                else "Sign in to search"
            )
            self._send_html(
                400,
                render_search_page(
                    account,
                    session.csrf_token,
                    query=query[:120],
                    error=message,
                ),
            )
            return 400
        self._send_html(
            200,
            render_search_page(
                account,
                session.csrf_token,
                query=query,
                results=results,
            ),
        )
        return 200

    def _post_logout(self) -> int:
        token = self._session_token()
        session = self.app.get_session(token)
        if token is None or session is None:
            return self._redirect("/login", set_cookie=self._clear_cookie())
        form = self._read_form("logout")
        try:
            self.app.logout(token, csrf_token=form.get("csrf_token"))
        except CsrfError as error:
            self._send_html(
                400,
                render_error_page("Request rejected", str(error)),
            )
            return 400
        return self._redirect("/login", set_cookie=self._clear_cookie())


def create_demo_server(
    host: str = DEFAULT_DEMO_HOST,
    port: int = DEFAULT_DEMO_PORT,
    *,
    application: DemoApplication | None = None,
    instrumentation: RequestInstrumentation | None = None,
) -> DemoHTTPServer:
    """Create a local-only demo server bound to a loopback address."""
    if host not in LOCAL_BIND_HOSTS:
        raise ValueError("The demo server only binds to local loopback hosts")
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be an integer from 0 to 65535")
    if application is not None and not isinstance(application, DemoApplication):
        raise TypeError("application must be a DemoApplication")
    if instrumentation is not None and not isinstance(
        instrumentation, RequestInstrumentation
    ):
        raise TypeError("instrumentation must be a RequestInstrumentation")
    resolved_app = application if application is not None else DemoApplication()
    resolved_instrumentation = (
        instrumentation if instrumentation is not None else RequestInstrumentation()
    )
    return DemoHTTPServer(
        (host, port),
        DemoRequestHandler,
        application=resolved_app,
        instrumentation=resolved_instrumentation,
    )


def run_demo_server(
    host: str = DEFAULT_DEMO_HOST,
    port: int = DEFAULT_DEMO_PORT,
) -> None:
    """Start the local synthetic demo app until interrupted."""
    server = create_demo_server(host, port)
    print(f"Synthetic demo listening on http://{host}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


__all__ = [
    "DEFAULT_DEMO_HOST",
    "DEFAULT_DEMO_PORT",
    "DemoHTTPServer",
    "DemoRequestHandler",
    "LOCAL_BIND_HOSTS",
    "ROUTES",
    "create_demo_server",
    "run_demo_server",
]

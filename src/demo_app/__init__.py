"""Independent local synthetic demo web application (Milestone 6)."""

from src.demo_app.data import (
    DEMO_CREDENTIALS,
    MAX_BIO_LENGTH,
    MAX_DISPLAY_NAME_LENGTH,
    MAX_SEARCH_QUERY_LENGTH,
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
    DemoHTTPServer,
    create_demo_server,
    run_demo_server,
)
from src.demo_app.state import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    AuthenticationRequiredError,
    CsrfError,
    DashboardData,
    DemoApplication,
    DemoSession,
    SessionHandle,
)

__all__ = [
    "ALLOWED_METHODS",
    "ALLOWED_ROUTE_LABELS",
    "AuthenticationRequiredError",
    "CsrfError",
    "DEFAULT_DEMO_HOST",
    "DEFAULT_DEMO_PORT",
    "DEMO_CREDENTIALS",
    "DashboardData",
    "DemoApplication",
    "DemoHTTPServer",
    "DemoSession",
    "MAX_BIO_LENGTH",
    "MAX_DISPLAY_NAME_LENGTH",
    "MAX_SEARCH_QUERY_LENGTH",
    "RequestInstrumentation",
    "RequestObservation",
    "SESSION_COOKIE_NAME",
    "SESSION_TTL_SECONDS",
    "SessionHandle",
    "SyntheticAccount",
    "SyntheticAccountRepository",
    "SyntheticCatalog",
    "SyntheticCatalogItem",
    "create_demo_server",
    "run_demo_server",
    "utc_now_iso",
]

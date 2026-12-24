"""In-memory sessions and application services for the synthetic demo app."""

from __future__ import annotations

import hmac
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from src.demo_app.data import (
    SyntheticAccount,
    SyntheticAccountRepository,
    SyntheticCatalog,
    SyntheticCatalogItem,
)

SESSION_COOKIE_NAME = "demo_session"
SESSION_TTL_SECONDS = 3600.0
MAX_ACTIVE_SESSIONS = 256


class AuthenticationRequiredError(Exception):
    """Raised when an authenticated demo workflow is requested without a session."""


class CsrfError(Exception):
    """Raised when a state-changing demo request has a missing or invalid token."""


@dataclass(frozen=True, slots=True)
class DemoSession:
    """Server-side authenticated session for one synthetic account."""

    username: str
    csrf_token: str = field(repr=False)
    created_at: float


@dataclass(frozen=True, slots=True)
class SessionHandle:
    """A newly created session and its opaque cookie token (never rendered)."""

    token: str = field(repr=False)
    session: DemoSession


@dataclass(frozen=True, slots=True)
class DashboardData:
    """Safe summary data shown on the fictional demo dashboard."""

    account: SyntheticAccount
    catalog_count: int


class DemoApplication:
    """Independent local demo state; it never reads or writes SentinelLens SQLite."""

    def __init__(
        self,
        *,
        accounts: SyntheticAccountRepository | None = None,
        catalog: SyntheticCatalog | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if accounts is not None and not isinstance(
            accounts, SyntheticAccountRepository
        ):
            raise TypeError("accounts must be a SyntheticAccountRepository")
        if catalog is not None and not isinstance(catalog, SyntheticCatalog):
            raise TypeError("catalog must be a SyntheticCatalog")
        if not callable(clock):
            raise TypeError("clock must be callable")
        self.accounts = accounts or SyntheticAccountRepository()
        self.catalog = catalog or SyntheticCatalog()
        self._clock = clock
        self._sessions: dict[str, DemoSession] = {}
        self._lock = threading.RLock()

    def _now(self) -> float:
        return float(self._clock())

    def login(self, username: object, password: object) -> SessionHandle | None:
        """Create a server-side session for valid synthetic credentials."""
        account = self.accounts.authenticate(username, password)
        if account is None:
            return None
        now = self._now()
        token = secrets.token_urlsafe(32)
        session = DemoSession(
            username=account.username,
            csrf_token=secrets.token_urlsafe(24),
            created_at=now,
        )
        with self._lock:
            self._prune_locked(now)
            while len(self._sessions) >= MAX_ACTIVE_SESSIONS:
                self._sessions.pop(next(iter(self._sessions)))
            self._sessions[token] = session
        return SessionHandle(token=token, session=session)

    def _prune_locked(self, now: float) -> None:
        expired = [
            token
            for token, session in self._sessions.items()
            if now - session.created_at >= SESSION_TTL_SECONDS
        ]
        for token in expired:
            del self._sessions[token]

    def get_session(self, token: object) -> DemoSession | None:
        if not isinstance(token, str) or not token:
            return None
        now = self._now()
        with self._lock:
            self._prune_locked(now)
            return self._sessions.get(token)

    def logout(self, token: object, *, csrf_token: object) -> bool:
        session = self.get_session(token)
        if session is None:
            return False
        if not isinstance(csrf_token, str) or not hmac.compare_digest(
            csrf_token, session.csrf_token
        ):
            raise CsrfError("Logout rejected: invalid form token")
        return self.revoke_session(token)

    def revoke_session(self, token: object) -> bool:
        if not isinstance(token, str) or not token:
            return False
        with self._lock:
            return self._sessions.pop(token, None) is not None

    def account_for_token(self, token: object) -> SyntheticAccount | None:
        session = self.get_session(token)
        if session is None:
            return None
        return self.accounts.get(session.username)

    def dashboard_data(self, token: object) -> DashboardData:
        account = self.account_for_token(token)
        if account is None:
            raise AuthenticationRequiredError("Sign in to view the demo dashboard")
        return DashboardData(
            account=account,
            catalog_count=len(self.catalog.all_items()),
        )

    def _require_session(self, token: object) -> DemoSession:
        session = self.get_session(token)
        if session is None:
            raise AuthenticationRequiredError("Sign in to continue")
        return session

    def update_profile(
        self,
        token: object,
        *,
        csrf_token: object,
        display_name: object,
        bio: object,
    ) -> SyntheticAccount:
        session = self._require_session(token)
        if not isinstance(csrf_token, str) or not hmac.compare_digest(
            csrf_token, session.csrf_token
        ):
            raise CsrfError("Profile update rejected: invalid form token")
        return self.accounts.update_profile(
            session.username,
            display_name=display_name,
            bio=bio,
        )

    def search(self, token: object, query: object) -> tuple[SyntheticCatalogItem, ...]:
        self._require_session(token)
        return self.catalog.search(query)

    def session_count(self) -> int:
        with self._lock:
            self._prune_locked(self._now())
            return len(self._sessions)


__all__ = [
    "AuthenticationRequiredError",
    "CsrfError",
    "DashboardData",
    "DemoApplication",
    "DemoSession",
    "MAX_ACTIVE_SESSIONS",
    "SESSION_COOKIE_NAME",
    "SESSION_TTL_SECONDS",
    "SessionHandle",
]

"""Synthetic in-memory accounts and catalog for the local demo application.

Every account, credential, and catalog record is fictional demo data. Passwords
are stored only as salted PBKDF2 hashes, and this module never writes to the
SentinelLens SQLite database or records request telemetry.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

PBKDF2_ITERATIONS = 60_000
MAX_DISPLAY_NAME_LENGTH = 60
MAX_BIO_LENGTH = 240
MAX_SEARCH_QUERY_LENGTH = 100
SEARCH_RESULT_LIMIT = 20

DEMO_CREDENTIALS: tuple[tuple[str, str], ...] = (
    ("demo_analyst", "synthetic-analyst-pass"),
    ("demo_manager", "synthetic-manager-pass"),
    ("demo_qa", "synthetic-qa-pass"),
)

_DEMO_ACCOUNTS: tuple[dict[str, str], ...] = (
    {
        "account_id": "DEMO-1001",
        "username": "demo_analyst",
        "display_name": "Demo Analyst",
        "role": "Support Analyst",
        "team": "Synthetic Support",
        "email": "demo.analyst@example.invalid",
        "bio": "Synthetic demo profile for trying search and profile workflows.",
    },
    {
        "account_id": "DEMO-1002",
        "username": "demo_manager",
        "display_name": "Demo Manager",
        "role": "Operations Manager",
        "team": "Synthetic Operations",
        "email": "demo.manager@example.invalid",
        "bio": "Synthetic demo profile used for dashboard and profile examples.",
    },
    {
        "account_id": "DEMO-1003",
        "username": "demo_qa",
        "display_name": "Demo QA Reviewer",
        "role": "QA Reviewer",
        "team": "Synthetic Quality",
        "email": "demo.qa@example.invalid",
        "bio": "Synthetic demo profile for QA and search scenarios.",
    },
)

_DEMO_CATALOG_ITEMS: tuple[dict[str, str], ...] = (
    {
        "item_id": "KB-001",
        "title": "Resetting a synthetic demo password",
        "category": "Accounts",
        "summary": "Steps for the fictional demo help desk to reset a test account.",
    },
    {
        "item_id": "KB-002",
        "title": "Reading the synthetic service dashboard",
        "category": "Monitoring",
        "summary": "Explains fictional widgets and sample metrics on the demo dashboard.",
    },
    {
        "item_id": "KB-003",
        "title": "Updating your fictional profile",
        "category": "Accounts",
        "summary": "How to edit demo display names and biographies safely.",
    },
    {
        "item_id": "KB-004",
        "title": "Searching the demo knowledge base",
        "category": "Search",
        "summary": "Tips for finding synthetic articles by title, category, or summary.",
    },
    {
        "item_id": "KB-005",
        "title": "Understanding synthetic latency samples",
        "category": "Monitoring",
        "summary": "A beginner overview of made-up response-time measurements.",
    },
    {
        "item_id": "KB-006",
        "title": "Reporting a fictional demo issue",
        "category": "Support",
        "summary": "Guidance for logging pretend support tickets in the demo workflow.",
    },
    {
        "item_id": "KB-007",
        "title": "Demo session privacy basics",
        "category": "Privacy",
        "summary": "Why the demo never records passwords, cookies, or personal data.",
    },
    {
        "item_id": "KB-008",
        "title": "Sample error burst checklist",
        "category": "Monitoring",
        "summary": "Checklist for reviewing imaginary error spikes in synthetic telemetry.",
    },
    {
        "item_id": "KB-009",
        "title": "Accessible forms in the demo",
        "category": "Support",
        "summary": "How labeled fields and readable errors help fictional demo users.",
    },
    {
        "item_id": "KB-010",
        "title": "Demo data retention reminder",
        "category": "Privacy",
        "summary": "Local demo data is ephemeral and uses only synthetic records.",
    },
    {
        "item_id": "KB-011",
        "title": "Synthetic search result limits",
        "category": "Search",
        "summary": "Search returns at most twenty matching fictional articles.",
    },
    {
        "item_id": "KB-012",
        "title": "Demo team directory overview",
        "category": "Accounts",
        "summary": "A tour of the fictional support, operations, and quality teams.",
    },
)


def _hash_password(password: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        PBKDF2_ITERATIONS,
    ).hex()


def _salt_for(username: str) -> str:
    return hashlib.sha256(f"sentinel-lens-demo:{username}".encode()).hexdigest()[:32]


def _validate_text(
    value: object,
    *,
    field_name: str,
    max_length: int,
    allow_empty: bool,
) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    cleaned = value.strip()
    if not cleaned and not allow_empty:
        raise ValueError(f"{field_name} must not be empty")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must be at most {max_length} characters")
    for character in cleaned:
        if (ord(character) < 32 and character != "\n") or ord(character) == 127:
            raise ValueError(f"{field_name} contains invalid control characters")
    return cleaned


@dataclass(frozen=True, slots=True)
class SyntheticAccount:
    """One fictional demo user profile."""

    account_id: str
    username: str
    display_name: str
    role: str
    team: str
    email: str
    bio: str


@dataclass(frozen=True, slots=True)
class SyntheticCatalogItem:
    """One fictional knowledge-base article available to demo search."""

    item_id: str
    title: str
    category: str
    summary: str


class SyntheticAccountRepository:
    """Thread-safe in-memory store of synthetic accounts and password hashes."""

    def __init__(
        self,
        accounts: Iterable[SyntheticAccount] | None = None,
        credentials: Iterable[tuple[str, str]] | None = None,
    ) -> None:
        if accounts is None:
            accounts = [SyntheticAccount(**item) for item in _DEMO_ACCOUNTS]
        if credentials is None:
            credentials = DEMO_CREDENTIALS
        self._lock = threading.RLock()
        self._accounts: dict[str, SyntheticAccount] = {}
        for account in accounts:
            if not isinstance(account, SyntheticAccount):
                raise TypeError("accounts must contain SyntheticAccount objects")
            if account.username in self._accounts:
                raise ValueError("duplicate synthetic username")
            self._accounts[account.username] = account
        self._credentials: dict[str, tuple[str, str]] = {}
        for username, password in credentials:
            if username not in self._accounts:
                raise ValueError("credential has no matching synthetic account")
            if not isinstance(password, str) or not password:
                raise ValueError("synthetic password must be a non-empty string")
            salt = _salt_for(username)
            self._credentials[username] = (salt, _hash_password(password, salt))

    def usernames(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._accounts)

    def get(self, username: str) -> SyntheticAccount | None:
        with self._lock:
            return self._accounts.get(username)

    def authenticate(self, username: object, password: object) -> SyntheticAccount | None:
        if not isinstance(username, str) or not isinstance(password, str):
            return None
        normalized = username.strip()
        with self._lock:
            credential = self._credentials.get(normalized)
            account = self._accounts.get(normalized)
        if credential is None or account is None:
            _hash_password(password, _salt_for("unknown"))
            return None
        salt, expected = credential
        candidate = _hash_password(password, salt)
        return account if hmac.compare_digest(candidate, expected) else None

    def update_profile(
        self,
        username: str,
        *,
        display_name: object,
        bio: object,
    ) -> SyntheticAccount:
        clean_name = _validate_text(
            display_name,
            field_name="Display name",
            max_length=MAX_DISPLAY_NAME_LENGTH,
            allow_empty=False,
        )
        clean_bio = _validate_text(
            bio,
            field_name="Bio",
            max_length=MAX_BIO_LENGTH,
            allow_empty=True,
        )
        with self._lock:
            account = self._accounts.get(username)
            if account is None:
                raise ValueError("Synthetic account does not exist")
            updated = replace(account, display_name=clean_name, bio=clean_bio)
            self._accounts[username] = updated
            return updated


class SyntheticCatalog:
    """Thread-safe fictional knowledge base with bounded text search."""

    def __init__(self, items: Iterable[SyntheticCatalogItem] | None = None) -> None:
        if items is None:
            items = [SyntheticCatalogItem(**item) for item in _DEMO_CATALOG_ITEMS]
        resolved = tuple(items)
        if any(not isinstance(item, SyntheticCatalogItem) for item in resolved):
            raise TypeError("items must contain SyntheticCatalogItem objects")
        self._items = resolved
        self._lock = threading.Lock()

    def all_items(self) -> tuple[SyntheticCatalogItem, ...]:
        return self._items

    def search(self, query: object) -> tuple[SyntheticCatalogItem, ...]:
        if not isinstance(query, str):
            raise ValueError("Search query must be a string")
        cleaned = query.strip()
        if not cleaned:
            raise ValueError("Enter a search term")
        if len(cleaned) > MAX_SEARCH_QUERY_LENGTH:
            raise ValueError(
                f"Search query must be at most {MAX_SEARCH_QUERY_LENGTH} characters"
            )
        needle = cleaned.casefold()
        with self._lock:
            matches = [
                item
                for item in self._items
                if needle in item.title.casefold()
                or needle in item.category.casefold()
                or needle in item.summary.casefold()
            ]
        return tuple(matches[:SEARCH_RESULT_LIMIT])


__all__ = [
    "DEMO_CREDENTIALS",
    "MAX_BIO_LENGTH",
    "MAX_DISPLAY_NAME_LENGTH",
    "MAX_SEARCH_QUERY_LENGTH",
    "PBKDF2_ITERATIONS",
    "SEARCH_RESULT_LIMIT",
    "SyntheticAccount",
    "SyntheticAccountRepository",
    "SyntheticCatalog",
    "SyntheticCatalogItem",
]

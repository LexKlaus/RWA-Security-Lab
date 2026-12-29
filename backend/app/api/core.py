"""Shared API machinery (Module 09): request context, access policy, tenant context, errors and audit.

Rules every endpoint follows:

* Access is declared with ``Access(...)``, ``Public`` or ``WebhookCaller``. A test fails if a route has none.
* Database work happens in ``platform.tx(principal)``, which sets the row-level security context. The commit
  finishes before the response is built, so a client never sees success for something that was not stored.
* A refusal raises ``ApiError``. It is audited in its own transaction after the failed one was rolled back.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
from fastapi import Request
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.config import Settings
from app.crypto.fieldenc import FieldCipher, parse_key
from app.services.auth import RateLimiter, csrf_token, token_hash

logger = logging.getLogger("rwa_lab.api")

# __Host- makes the browser insist on Secure, Path=/ and no Domain attribute.
SESSION_COOKIE = "__Host-rwa_session"
CSRF_HEADER = "x-csrf-token"
IDLE_TIMEOUT = timedelta(minutes=15)
ABSOLUTE_TIMEOUT = timedelta(hours=8)
STEP_UP_WINDOW = timedelta(minutes=10)
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

ROLES = (
    "investor",
    "firm_admin",
    "issuer_operator",
    "compliance_officer",
    "custodian_operator",
    "auditor",
)


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID | None
    username: str
    role: str
    org_id: str | None = None
    investor_id: str | None = None
    session_hash: bytes = b""
    mfa_at: datetime | None = None


ANONYMOUS = Principal(None, "anonymous", "anonymous")
WEBHOOK = Principal(None, "kyc-provider", "kyc_webhook")


class ApiError(Exception):
    """A refusal with a stable, generic code. ``audit`` = (action, target) records it as a denied attempt."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        audit: tuple[str, str] | None = None,
        headers: dict[str, str] | None = None,
        detail: dict[str, Any] | None = None,
    ):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message
        self.audit, self.headers, self.detail = audit, headers or {}, detail or {}


def not_found(action: str, target: str) -> ApiError:
    """Same answer whether the object does not exist or belongs to someone else (API1:2023)."""
    return ApiError(404, "not_found", "No such record.", audit=(action, target))


class Platform:
    """Everything the endpoints need. Tests build one with their own database, keys and clock."""

    def __init__(self, settings: Settings, clock: Callable[[], float] = time.time):
        url = settings.database_url.get_secret_value()
        key = settings.data_key.get_secret_value()
        hooks = [
            settings.webhook_secret.get_secret_value(),
            settings.webhook_secret_previous.get_secret_value(),
        ]
        if not (url and key and hooks[0]):
            raise RuntimeError("API not configured: database, data key and webhook secret are required")
        self.cipher = FieldCipher({1: parse_key(key)}, 1)
        self.webhook_secrets = [s for s in hooks if s]
        self.allowed_origins = settings.allowed_origins
        self.limiter = RateLimiter()
        self.clock = clock
        self.pool = ConnectionPool(url, min_size=0, max_size=10, timeout=5, open=True)

    def close(self) -> None:
        self.pool.close()

    def now(self) -> datetime:
        return datetime.fromtimestamp(self.clock(), UTC)

    @contextmanager
    def tx(self, principal: Principal) -> Iterator[psycopg.Connection]:
        """One transaction with the tenant context of ``principal`` (dropped automatically at its end)."""
        with self.pool.connection() as conn, conn.transaction():
            conn.execute(
                "SELECT set_config('app.role', %s, true), set_config('app.org_id', %s, true),"
                " set_config('app.investor_id', %s, true), set_config('app.user_id', %s, true)",
                (
                    principal.role,
                    principal.org_id or "",
                    principal.investor_id or "",
                    str(principal.user_id or ""),
                ),
            )
            yield conn

    def limit(self, scope: str, key: str, limit: int, per_seconds: float) -> None:
        wait = self.limiter.hit(scope, key, limit, per_seconds, self.clock())
        if wait:
            # Logged, not audited: otherwise a flood of requests would become a flood of audit rows.
            logger.warning("rate limit reached scope=%s", scope)
            raise ApiError(429, "rate_limited", "Too many requests.", headers={"Retry-After": str(wait)})


def audit(
    conn: psycopg.Connection,
    platform: Platform,
    principal: Principal,
    request: Request,
    action: str,
    target: str,
    outcome: str = "success",
    **detail: Any,
) -> None:
    """Append one audit entry inside the caller's transaction. Never pass personal data or secrets here."""
    conn.execute(
        "INSERT INTO audit_log (at, actor, actor_role, org_id, action, target, outcome, request_id, detail)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            platform.now(),
            principal.username,
            principal.role,
            principal.org_id,
            action,
            target[:120],
            outcome,
            request.state.request_id,
            Jsonb(detail),
        ),
    )


def get_platform(request: Request) -> Platform:
    return request.app.state.platform()


def client_ip(request: Request) -> str:
    # The direct peer only. X-Forwarded-For is ignored because any client can send it.
    return request.client.host if request.client else "unknown"


def check_origin(request: Request, platform: Platform) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in platform.allowed_origins:
        raise ApiError(
            403, "bad_origin", "Request origin not allowed.", audit=("csrf.origin", request.url.path)
        )


class Access:
    """Function-level authorisation, declared on every endpoint: which roles, whether MFA must be recent."""

    def __init__(self, *roles: str, mfa: bool = False):
        unknown = set(roles) - set(ROLES)
        if unknown or not roles:
            raise ValueError(f"unknown or missing roles: {unknown}")
        self.roles, self.mfa = frozenset(roles), mfa

    def __call__(self, request: Request) -> Principal:
        platform = get_platform(request)
        principal = authenticate(request, platform)
        request.state.principal = principal
        platform.limit("user", str(principal.user_id), 120, 60)
        endpoint = f"{request.method} {request.scope['route'].path}"
        if request.method not in SAFE_METHODS:
            check_origin(request, platform)
            supplied = request.headers.get(CSRF_HEADER, "")
            expected = csrf_token(request.cookies[SESSION_COOKIE])
            if token_hash(supplied) != token_hash(expected):
                raise ApiError(403, "csrf", "Missing or wrong CSRF token.", audit=("csrf.token", endpoint))
        if principal.role not in self.roles:
            raise ApiError(
                403, "forbidden", "Not allowed for this account.", audit=("access.denied", endpoint)
            )
        if self.mfa and not (principal.mfa_at and platform.now() - principal.mfa_at <= STEP_UP_WINDOW):
            raise ApiError(403, "mfa_required", "Confirm with a one-time code first.")
        return principal


def Public(request: Request) -> Platform:  # noqa: N802 - used like Access(...) in signatures
    """Marks an endpoint that needs no session. It must do its own rate limiting."""
    platform = get_platform(request)
    if request.method not in SAFE_METHODS:
        check_origin(request, platform)
    return platform


def authenticate(request: Request, platform: Platform) -> Principal:
    """Resolve the session cookie. The account is re-read on every request, so disabling it works at once."""
    refused = ApiError(401, "not_authenticated", "Sign in first.")
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 100:
        raise refused
    digest, now = token_hash(token), platform.now()
    with platform.tx(ANONYMOUS) as conn:
        row = conn.execute(
            "SELECT u.user_id, u.username, u.role, u.org_id, u.investor_id, u.disabled,"
            " s.last_seen_at, s.expires_at, s.mfa_at, s.revoked_at"
            " FROM sessions s JOIN users u USING (user_id) WHERE s.token_hash = %s",
            (digest,),
        ).fetchone()
        if row is None:
            raise refused
        user_id, username, role, org_id, investor_id, disabled, seen, expires, mfa_at, revoked = row
        if disabled or revoked or now >= expires or now - seen >= IDLE_TIMEOUT:
            raise refused
        if now - seen > timedelta(seconds=30):
            conn.execute("UPDATE sessions SET last_seen_at = %s WHERE token_hash = %s", (now, digest))
    return Principal(user_id, username, role, org_id, investor_id, digest, mfa_at)

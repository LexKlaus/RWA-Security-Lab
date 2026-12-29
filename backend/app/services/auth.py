"""Authentication primitives (Module 09, CTL-21, CTL-24, CTL-25). No I/O: easy to test in isolation.

The authenticator is SIMULATED: TOTP (RFC 6238) codes come from a lab tool, not from a user's phone. TOTP is
not phishing-resistant; a production system should prefer passkeys (WebAuthn) for staff.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from collections import OrderedDict

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

TOTP_STEP = 30

# argon2-cffi defaults follow RFC 9106 (low-memory profile: 64 MiB, 3 iterations, 4 lanes).
_hasher = PasswordHasher()
_dummy_hash: str | None = None


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    """Constant work: an unknown user (``stored is None``) costs one hash verification too."""
    global _dummy_hash
    if stored is None:
        if _dummy_hash is None:
            _dummy_hash = _hasher.hash(secrets.token_urlsafe(16))
        candidate = _dummy_hash
    else:
        candidate = stored
    try:
        _hasher.verify(candidate, password)
    except (VerificationError, InvalidHashError):
        return False
    return stored is not None


# ---------------------------------------------------------------- TOTP (RFC 6238, SHA-1, 6 digits)


def totp_at_step(secret: bytes, step: int, digits: int = 6) -> str:
    mac = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    code = int.from_bytes(mac[offset : offset + 4], "big") & 0x7FFFFFFF
    return str(code % 10**digits).zfill(digits)


def totp_match(secret: bytes, code: str, now: float, last_step: int) -> int | None:
    """Return the matching time step (current or one either side), or None. Steps already used never match."""
    current = int(now) // TOTP_STEP
    found = None
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(totp_at_step(secret, step), code) and step > last_step:
            found = step
    return found


# ---------------------------------------------------------------- session and CSRF tokens


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def csrf_token(session_token: str) -> str:
    """Bound to the session, never stored; a page on another origin can read neither the cookie nor this."""
    return hmac.new(session_token.encode(), b"rwa-lab:csrf:v1", hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- webhook signatures (CTL-25)

WEBHOOK_WINDOW = 300


class WebhookRejected(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def sign_webhook(secret: str, timestamp: int, body: bytes) -> str:
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return "v1=" + mac.hexdigest()


def verify_webhook(
    secrets_: list[str], timestamp: str | None, signature: str | None, body: bytes, now: float
) -> None:
    """Check the signature over ``timestamp.body``, then the time window. Raises WebhookRejected.

    Several secrets may be active so the shared secret can be rotated without losing events. The caller must
    also refuse an event id it has seen before.
    """
    if not secrets_:
        raise WebhookRejected("not_configured")
    if not timestamp or not signature:
        raise WebhookRejected("missing_signature")
    if not (timestamp.isascii() and timestamp.isdigit() and len(timestamp) <= 12):
        raise WebhookRejected("bad_timestamp")
    ts = int(timestamp)
    supplied = signature.encode()
    if not any([hmac.compare_digest(sign_webhook(s, ts, body).encode(), supplied) for s in secrets_]):
        raise WebhookRejected("bad_signature")
    if abs(now - ts) > WEBHOOK_WINDOW:
        raise WebhookRejected("outside_window")


# ---------------------------------------------------------------- rate limiting (CTL-24)


class RateLimiter:
    """Token buckets in process memory (ADR-0018). Correct for the lab's single API process only."""

    def __init__(self, max_keys: int = 10_000):
        self._buckets: OrderedDict[tuple[str, str], tuple[float, float]] = OrderedDict()
        self._max_keys = max_keys
        self._lock = threading.Lock()

    def hit(self, scope: str, key: str, limit: int, per_seconds: float, now: float) -> int:
        """Take one token. Returns 0 if allowed, otherwise the number of seconds to wait."""
        rate = limit / per_seconds
        with self._lock:
            tokens, last = self._buckets.pop((scope, key), (float(limit), now))
            tokens = min(float(limit), tokens + max(0.0, now - last) * rate)
            allowed = tokens >= 1
            self._buckets[(scope, key)] = (tokens - 1 if allowed else tokens, now)
            while len(self._buckets) > self._max_keys:
                self._buckets.popitem(last=False)
        return 0 if allowed else max(1, int((1 - tokens) / rate) + 1)

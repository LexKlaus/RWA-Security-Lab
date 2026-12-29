"""Sign-in, simulated MFA and sessions (CTL-21, CTL-24)."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.core import (
    ABSOLUTE_TIMEOUT,
    ANONYMOUS,
    ROLES,
    SESSION_COOKIE,
    STEP_UP_WINDOW,
    Access,
    ApiError,
    Platform,
    Principal,
    Public,
    audit,
    client_ip,
    get_platform,
)
from app.api.schemas import LoginIn, MfaIn, SessionOut, StatusOut
from app.crypto.fieldenc import aad
from app.services.auth import csrf_token, new_session_token, token_hash, totp_match, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
AnyUser = Annotated[Principal, Depends(Access(*ROLES))]

MAX_FAILURES = 10
LOCK_TIME = timedelta(minutes=15)


def _start_session(conn, platform: Platform, response: Response, user_id, mfa: bool, expires=None) -> str:
    token, now = new_session_token(), platform.now()
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, last_seen_at, expires_at, mfa_at)"
        " VALUES (%s,%s,%s,%s,%s,%s)",
        (token_hash(token), user_id, now, now, expires or now + ABSOLUTE_TIMEOUT, now if mfa else None),
    )
    response.set_cookie(SESSION_COOKIE, token, httponly=True, secure=True, samesite="strict", path="/")
    return token


def _session_out(conn, token: str, p: Principal, mfa_active: bool) -> SessionOut:
    org = conn.execute("SELECT name FROM organisations WHERE org_id = %s", (p.org_id,)).fetchone()[0]
    return SessionOut(
        username=p.username,
        role=p.role,
        org_id=p.org_id,
        org_name=org,
        investor_id=p.investor_id,
        mfa_active=mfa_active,
        csrf_token=csrf_token(token),
    )


def _count_failure(conn, platform: Platform, user_id) -> None:
    """Password and one-time-code failures share one counter; reaching the limit locks for LOCK_TIME.

    Only a correct one-time code resets the counter. If the password did, someone who knows it could
    guess codes forever.
    """
    conn.execute(
        "UPDATE users SET"
        " failed_logins = CASE WHEN failed_logins + 1 >= %(max)s THEN 0"
        " ELSE failed_logins + 1 END,"
        " locked_until = CASE WHEN failed_logins + 1 >= %(max)s THEN %(until)s ELSE locked_until END"
        " WHERE user_id = %(id)s",
        {"max": MAX_FAILURES, "until": platform.now() + LOCK_TIME, "id": user_id},
    )


@router.post("/login")
def login(
    body: LoginIn, request: Request, response: Response, platform: Annotated[Platform, Depends(Public)]
) -> SessionOut:
    platform.limit("login-ip", client_ip(request), 30, 60)
    platform.limit("login-user", f"{client_ip(request)}|{body.username}", 5, 60)
    with platform.tx(ANONYMOUS) as conn:
        row = conn.execute(
            "SELECT user_id, password_hash, role, org_id, investor_id, disabled, locked_until"
            " FROM users WHERE username = %s",
            (body.username,),
        ).fetchone()
    # Hash outside the transaction so slow verifications do not hold database connections.
    password_ok = verify_password(row[1] if row else None, body.password)
    blocked = bool(row) and (row[5] or (row[6] is not None and platform.now() < row[6]))
    if not password_ok or blocked:
        if row and not blocked:
            with platform.tx(ANONYMOUS) as conn:
                _count_failure(conn, platform, row[0])
        # Same answer for unknown user, wrong password, disabled and locked account.
        raise ApiError(
            401,
            "login_failed",
            "Wrong user name or password.",
            audit=("auth.login", body.username if row else "unknown"),
        )
    principal = Principal(row[0], body.username, row[2], row[3], row[4])
    with platform.tx(principal) as conn:
        token = _start_session(conn, platform, response, principal.user_id, mfa=False)
        audit(conn, platform, principal, request, "auth.login", principal.username)
        return _session_out(conn, token, principal, mfa_active=False)


@router.post("/mfa")
def confirm_mfa(
    body: MfaIn,
    request: Request,
    response: Response,
    user: AnyUser,
    platform: Annotated[Platform, Depends(get_platform)],
) -> SessionOut:
    """Check a simulated one-time code. The session token is replaced, so an older copy stops working."""
    platform.limit("mfa", str(user.user_id), 5, 60)
    with platform.tx(user) as conn:
        secret_enc, last_step, locked = conn.execute(
            "SELECT totp_secret_enc, totp_last_step, locked_until FROM users"
            " WHERE user_id = %s FOR NO KEY UPDATE",
            (user.user_id,),
        ).fetchone()
        secret = platform.cipher.decrypt(secret_enc, aad("users", "totp_secret", str(user.user_id)))
        locked_now = locked is not None and platform.now() < locked
        step = None if locked_now else totp_match(secret, body.code, platform.clock(), last_step)
        if step is None:
            if not locked_now:
                _count_failure(conn, platform, user.user_id)
        else:
            conn.execute(
                "UPDATE users SET totp_last_step = %s, failed_logins = 0 WHERE user_id = %s",
                (step, user.user_id),
            )
            expires = conn.execute(
                "UPDATE sessions SET revoked_at = %s WHERE token_hash = %s RETURNING expires_at",
                (platform.now(), user.session_hash),
            ).fetchone()[0]
            token = _start_session(conn, platform, response, user.user_id, mfa=True, expires=expires)
            audit(conn, platform, user, request, "auth.mfa", user.username)
            return _session_out(conn, token, user, mfa_active=True)
    raise ApiError(401, "mfa_failed", "Wrong or already used code.", audit=("auth.mfa", user.username))


@router.get("/session")
def session(
    request: Request, user: AnyUser, platform: Annotated[Platform, Depends(get_platform)]
) -> SessionOut:
    active = user.mfa_at is not None and platform.now() - user.mfa_at <= STEP_UP_WINDOW
    with platform.tx(user) as conn:
        return _session_out(conn, request.cookies[SESSION_COOKIE], user, active)


@router.post("/logout")
def logout(
    request: Request, response: Response, user: AnyUser, platform: Annotated[Platform, Depends(get_platform)]
) -> StatusOut:
    with platform.tx(user) as conn:
        conn.execute(
            "UPDATE sessions SET revoked_at = %s WHERE token_hash = %s", (platform.now(), user.session_hash)
        )
        audit(conn, platform, user, request, "auth.logout", user.username)
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return StatusOut(status="signed_out")


@router.post("/logout-all")
def logout_all(
    request: Request, response: Response, user: AnyUser, platform: Annotated[Platform, Depends(get_platform)]
) -> StatusOut:
    with platform.tx(user) as conn:
        conn.execute(
            "UPDATE sessions SET revoked_at = %s WHERE user_id = %s AND revoked_at IS NULL",
            (platform.now(), user.user_id),
        )
        audit(conn, platform, user, request, "auth.logout_all", user.username)
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="strict")
    return StatusOut(status="signed_out_everywhere")

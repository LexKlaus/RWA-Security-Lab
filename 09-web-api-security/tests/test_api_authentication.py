"""Authentication, sessions and simulated MFA (API-AUTH-xx; CTL-21, TM-036)."""

from __future__ import annotations

import subprocess
import sys

import pytest
from api_lab import API, PORTAL, lab, template
from app.api.core import SESSION_COOKIE
from app.services.auth import token_hash, totp_at_step, totp_match


def _post_login(lab, username, password, client=None):
    return (client or lab.client()).post(f"{API}/auth/login", json={"username": username, "password": password})


# RFC 6238 appendix B, SHA-1 vectors (8 digits, 20-byte secret)
@pytest.mark.parametrize(
    ("unix_time", "expected"),
    [(59, "94287082"), (1111111109, "07081804"), (1234567890, "89005924"), (20000000000, "65353130")],
)
def test_API_AUTH_01_totp_matches_the_rfc_vectors(unix_time, expected):
    assert totp_at_step(b"12345678901234567890", unix_time // 30, digits=8) == expected


def test_API_AUTH_02_totp_window_is_one_step_and_used_steps_are_refused():
    secret, now = b"x" * 20, 3_000_000
    step = now // 30
    assert totp_match(secret, totp_at_step(secret, step), now, 0) == step
    assert totp_match(secret, totp_at_step(secret, step - 1), now, 0) == step - 1
    assert totp_match(secret, totp_at_step(secret, step - 2), now, 0) is None
    assert totp_match(secret, totp_at_step(secret, step), now, step) is None


def test_API_AUTH_03_unknown_user_wrong_password_and_locked_account_look_the_same(lab):
    answers = [
        _post_login(lab, "nobody.here", "whatever"),
        _post_login(lab, "ada.investor", "wrong"),
    ]
    with lab.owner() as conn:
        conn.execute("UPDATE users SET locked_until = to_timestamp(%s) WHERE username = 'ada.investor'", (4e9,))
    answers.append(_post_login(lab, "ada.investor", lab.template.credentials["ada.investor"][0]))
    assert {r.status_code for r in answers} == {401}
    assert len({r.text for r in answers}) == 1
    assert all("set-cookie" not in r.headers for r in answers)


def test_API_AUTH_04_cookie_attributes_and_token_only_stored_as_hash(lab):
    r = _post_login(lab, "ada.investor", lab.template.credentials["ada.investor"][0])
    cookie = r.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    for attribute in ("HttpOnly", "Secure", "SameSite=strict", "Path=/"):
        assert attribute in cookie
    assert "Domain" not in cookie
    token = cookie.split("=", 1)[1].split(";")[0]
    assert token not in r.text
    with lab.owner() as conn:
        stored = [bytes(x[0]) for x in conn.execute("SELECT token_hash FROM sessions")]
        dump = str(conn.execute("SELECT * FROM users").fetchall())
    assert stored == [token_hash(token)]
    assert lab.template.credentials["ada.investor"][0] not in dump
    assert lab.template.credentials["ada.investor"][1].hex() not in dump


def test_API_AUTH_05_session_expires_when_idle(lab):
    c = lab.login("ada.investor", mfa=False)
    lab.clock.advance(14 * 60)
    assert c.get(f"{API}/auth/session").status_code == 200  # activity extends the idle timer
    lab.clock.advance(14 * 60)
    assert c.get(f"{API}/auth/session").status_code == 200
    lab.clock.advance(15 * 60)
    assert c.get(f"{API}/auth/session").status_code == 401


def test_API_AUTH_06_session_has_an_absolute_lifetime_that_mfa_does_not_extend(lab):
    c = lab.login("ada.investor", mfa=False)
    for _ in range(8 * 6 - 1):
        lab.clock.advance(10 * 60)
        assert c.get(f"{API}/auth/session").status_code == 200
    r = c.post(f"{API}/auth/mfa", json={"code": lab.code("ada.investor")})
    assert r.status_code == 200
    lab.clock.advance(10 * 60)
    assert c.get(f"{API}/auth/session").status_code == 401


def test_API_AUTH_07_logout_revokes_the_session_on_the_server(lab):
    c = lab.login("ada.investor", mfa=False)
    stolen = c.cookies[SESSION_COOKIE]
    assert c.post(f"{API}/auth/logout").status_code == 200
    thief = lab.client()
    thief.cookies.set(SESSION_COOKIE, stolen)
    assert thief.get(f"{API}/auth/session").status_code == 401


def test_API_AUTH_08_logout_everywhere_ends_other_sessions_of_this_user_only(lab):
    a1, a2 = lab.login("ada.investor", mfa=False), lab.login("ada.investor", mfa=False)
    ben = lab.login("ben.investor", mfa=False)
    assert a1.post(f"{API}/auth/logout-all").status_code == 200
    assert a2.get(f"{API}/auth/session").status_code == 401
    assert ben.get(f"{API}/auth/session").status_code == 200


def test_API_AUTH_09_mfa_replaces_the_session_token(lab):
    c = lab.login("ada.investor", mfa=False)
    before = c.cookies[SESSION_COOKIE]
    assert c.post(f"{API}/auth/mfa", json={"code": lab.code("ada.investor")}).json()["mfa_active"] is True
    assert c.cookies[SESSION_COOKIE] != before
    old = lab.client()
    old.cookies.set(SESSION_COOKIE, before)
    assert old.get(f"{API}/auth/session").status_code == 401


def test_API_AUTH_10_one_time_code_cannot_be_replayed_in_another_session(lab):
    lab.login("ada.investor")
    second = lab.login("ada.investor", mfa=False)
    r = second.post(f"{API}/auth/mfa", json={"code": lab.code("ada.investor")})
    assert (r.status_code, r.json()["error"]) == (401, "mfa_failed")
    lab.clock.advance(60)
    assert second.post(f"{API}/auth/mfa", json={"code": lab.code("ada.investor")}).status_code == 200


def test_API_AUTH_11_step_up_expires_after_ten_minutes(lab):
    c = lab.login("ada.investor")
    assert c.post(f"{API}/redemptions", json={"units": "1"}).status_code == 201
    lab.clock.advance(601)
    r = c.post(f"{API}/redemptions", json={"units": "1"})
    assert (r.status_code, r.json()["error"]) == (403, "mfa_required")
    assert c.get(f"{API}/auth/session").json()["mfa_active"] is False


def test_API_AUTH_12_account_locks_after_ten_failures_and_unlocks_later(lab):
    good = lab.template.credentials["ada.investor"][0]
    for _ in range(10):
        assert _post_login(lab, "ada.investor", "wrong").status_code == 401
        lab.clock.advance(13)  # stay under the rate limit, so that the lock itself is tested
    assert _post_login(lab, "ada.investor", good).status_code == 401
    lab.clock.advance(15 * 60 + 1)
    assert _post_login(lab, "ada.investor", good).status_code == 200


def test_API_AUTH_13_password_does_not_reset_the_counter_of_wrong_codes(lab):
    """Someone who knows the password must not get unlimited guesses at the one-time code."""
    for i in range(10):
        c = lab.login("ada.investor", mfa=False)
        r = c.post(f"{API}/auth/mfa", json={"code": f"{i:06d}"})
        assert r.status_code == 401
        lab.clock.advance(13)
    c = lab.client()
    assert _post_login(lab, "ada.investor", lab.template.credentials["ada.investor"][0], c).status_code == 401


def test_API_AUTH_14_disabling_an_account_ends_its_session_at_once(lab):
    c = lab.login("issuer.one")
    with lab.owner() as conn:
        conn.execute("UPDATE users SET disabled = true WHERE username = 'issuer.one'")
    assert c.get(f"{API}/admin/assets").status_code == 401
    # Found by the control-removal check (API-MUT-11): the account must also be unable to sign in again.
    r = _post_login(lab, "issuer.one", lab.template.credentials["issuer.one"][0])
    assert r.status_code == 401 and "set-cookie" not in r.headers


@pytest.mark.parametrize("token", ["", "x", "' OR 1=1 --", "a" * 5000])
def test_API_AUTH_15_invented_session_tokens_are_refused(lab, token):
    c = lab.client()
    r = c.get(f"{API}/auth/session", headers={"cookie": f"{SESSION_COOKIE}={token}"})
    assert r.status_code == 401


@pytest.mark.parametrize("header", [None, "", "0" * 64])
def test_API_AUTH_16_state_change_without_csrf_token_is_refused(lab, header):
    c = lab.login("ada.investor")
    if header is None:
        del c.headers["x-csrf-token"]
    else:
        c.headers["x-csrf-token"] = header
    r = c.post(f"{API}/redemptions", json={"units": "1"})
    assert (r.status_code, r.json()["error"]) == (403, "csrf")


def test_API_AUTH_17_csrf_token_of_another_session_is_refused(lab):
    ada, ben = lab.login("ada.investor"), lab.login("ben.investor")
    ada.headers["x-csrf-token"] = ben.headers["x-csrf-token"]
    assert ada.post(f"{API}/redemptions", json={"units": "1"}).json()["error"] == "csrf"


def test_API_AUTH_18_foreign_origin_is_refused_portal_origin_is_accepted(lab):
    c = lab.login("ada.investor")
    bad = c.post(f"{API}/redemptions", json={"units": "1"}, headers={"origin": "https://evil.example"})
    assert (bad.status_code, bad.json()["error"]) == (403, "bad_origin")
    assert c.post(f"{API}/redemptions", json={"units": "1"}, headers={"origin": PORTAL}).status_code == 201
    login = {"username": "ada.investor", "password": lab.template.credentials["ada.investor"][0]}
    r = lab.client().post(f"{API}/auth/login", json=login, headers={"origin": "null"})
    assert r.status_code == 403


def test_API_AUTH_19_production_password_hashing_parameters():
    """RFC 9106 low-memory profile: Argon2id, 64 MiB, 3 passes. A fresh import ignores the test's cheap hasher."""
    code = "from app.services.auth import hash_password; print(hash_password('x'))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.startswith("$argon2id$v=19$m=65536,t=3,p=4$")

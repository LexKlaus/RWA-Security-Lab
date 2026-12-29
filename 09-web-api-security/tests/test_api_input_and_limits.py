"""Input validation, rate limits, wallet binding and headers (API-IN-xx, API-RL-xx; CTL-23, CTL-24, TM-037)."""

from __future__ import annotations

import pytest
from api_lab import API, URL, lab, template
from app.config import Settings
from app.services.auth import RateLimiter
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

INVESTOR = {
    "investor_id": "INV-0100",
    "org_id": "ORG-FIRM-A",
    "legal_name": "Eve Invented",
    "date_of_birth": "1970-02-03",
    "country_code": 901,
    "investor_type": "professional",
}


@pytest.mark.parametrize(
    "units", ["0", "-1", "1.5", "1e9", "", " 1", "0x10", "9" * 31, 5, None, ["1"], {"$gt": "0"}, "١"]
)
def test_API_IN_01_amounts_are_strict_decimal_strings(lab, units):
    r = lab.login("ada.investor").post(f"{API}/redemptions", json={"units": units})
    assert r.status_code == 422, units


@pytest.mark.parametrize(
    "change",
    [
        {"investor_id": "INV-1'; DROP TABLE users;--"},
        {"legal_name": "<script>alert(1)</script>"},
        {"legal_name": "Eve\nadmin logged in"},
        {"legal_name": "x" * 101},
        {"date_of_birth": "1970-02-31"},
        {"country_code": "901"},
        {"country_code": 0},
        {"investor_type": "vip"},
        {"role": "auditor"},
        {"org_id": "ORG-NOPE"},
        {"org_id": "ORG-ISSUER"},
    ],
)
def test_API_IN_02_investor_registration_refuses_bad_fields(lab, change):
    r = lab.login("compliance.one").post(f"{API}/admin/investors", json=INVESTOR | change)
    assert r.status_code == 422, r.text
    with lab.owner() as conn:
        assert conn.execute("SELECT count(*) FROM investors").fetchone() == (4,)


def test_API_IN_03_valid_registration_works_once(lab):
    officer = lab.login("compliance.one")
    r = officer.post(f"{API}/admin/investors", json=INVESTOR)
    assert (r.status_code, r.json()["legal_name"]) == (201, "E*** I***")
    assert officer.post(f"{API}/admin/investors", json=INVESTOR).status_code == 409


@pytest.mark.parametrize(
    "path",
    ["/investors/INV-0001'--", "/investors/..%2f..%2fetc", "/investors?limit=101", "/investors?limit=0",
     "/investors?offset=-1", "/investors?limit=abc", "/redemptions/RED-xyz"],
)  # fmt: skip
def test_API_IN_04_path_and_query_parameters_are_validated(lab, path):
    r = lab.login("compliance.one", mfa=False).get(API + path)
    assert r.status_code in (404, 422) and "syntax" not in r.text


def test_API_IN_05_body_size_is_limited_with_and_without_a_length(lab):
    c = lab.client()
    big = b"x" * (16 * 1024 + 1)
    assert c.post(f"{API}/auth/login", content=big).status_code == 413
    chunks = (b"x" * 1024 for _ in range(17))  # chunked transfer: no Content-Length header
    assert c.post(f"{API}/auth/login", content=chunks).status_code == 413


def test_API_IN_06_api_responses_carry_security_headers(lab):
    for r in (lab.client().get(f"{API}/auth/session"), lab.login("ada.investor").get(f"{API}/investors")):
        assert r.headers["cache-control"] == "no-store"
        assert r.headers["x-content-type-options"] == "nosniff"
        assert "default-src 'none'" in r.headers["content-security-policy"]
        assert len(r.headers["x-request-id"]) == 32
        assert "access-control-allow-origin" not in r.headers


def test_API_IN_07_unconfigured_api_answers_503_not_500():
    from app.api.setup import install

    app = install(FastAPI())
    app.state.platform = _not_configured
    r = TestClient(app).get(f"{API}/auth/session")
    assert (r.status_code, r.json()["error"]) == (503, "unavailable")


def _not_configured():
    from app.api.setup import NotConfigured

    raise NotConfigured


@pytest.mark.parametrize(
    "kwargs",
    [
        {"data_key": "short"},
        {"webhook_secret": "too-short"},
        {"portal_origins": "https://portal.example.com"},
        {"portal_origins": "http://127.0.0.1:8080,http://evil.example"},
    ],
)
def test_API_IN_08_unsafe_settings_are_refused_without_showing_the_value(kwargs):
    with pytest.raises(ValidationError):
        Settings(**kwargs)


# ---------------------------------------------------------------- rate limits


def test_API_RL_01_token_bucket_refills_over_time():
    rl = RateLimiter()
    assert [rl.hit("s", "k", 3, 60, 0) for _ in range(3)] == [0, 0, 0]
    assert rl.hit("s", "k", 3, 60, 0) > 0
    assert rl.hit("s", "other", 3, 60, 0) == 0
    assert rl.hit("s", "k", 3, 60, 20) == 0
    assert rl.hit("s", "k", 3, 60, 20) > 0


def test_API_RL_02_memory_is_bounded():
    rl = RateLimiter(max_keys=100)
    for i in range(1000):
        rl.hit("s", str(i), 1, 60, 0)
    assert len(rl._buckets) == 100


def test_API_RL_03_login_is_limited_per_account_and_per_address(lab):
    c = lab.client()
    codes = [
        c.post(f"{API}/auth/login", json={"username": "ada.investor", "password": "x"}).status_code for _ in range(7)
    ]
    assert codes == [401] * 5 + [429] * 2
    codes = [c.post(f"{API}/auth/login", json={"username": f"user{i}", "password": "x"}).status_code for i in range(30)]
    assert codes[-1] == 429  # password spraying over many accounts hits the address limit


def test_API_RL_04_signed_in_users_are_limited_and_told_when_to_retry(lab):
    c = lab.login("ada.investor", mfa=False)
    codes = [c.get(f"{API}/auth/session").status_code for _ in range(125)]
    assert codes[:119] == [200] * 119 and codes[-1] == 429
    r = c.get(f"{API}/auth/session")
    lab.clock.advance(int(r.headers["retry-after"]))
    assert c.get(f"{API}/auth/session").status_code == 200


def test_API_RL_05_one_time_codes_are_limited(lab):
    c = lab.login("ada.investor", mfa=False)
    codes = [c.post(f"{API}/auth/mfa", json={"code": "000000"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_API_RL_06_forwarded_header_does_not_change_the_address(lab):
    c = lab.client()
    codes = [
        c.post(
            f"{API}/auth/login",
            json={"username": f"user{i}", "password": "x"},
            headers={"x-forwarded-for": f"10.0.0.{i}"},
        ).status_code
        for i in range(31)
    ]
    assert codes[-1] == 429


# ---------------------------------------------------------------- wallet binding (BR-02)


def _bind(client, account, *, signer=None, text=None):
    ch = client.post(f"{API}/wallets/challenge", json={"wallet": account.address}).json()
    message = encode_defunct(text=text or ch["message"])
    sig = (signer or account).sign_message(message).signature.hex()
    body = {"nonce": ch["nonce"], "signature": "0x" + sig.removeprefix("0x")}
    return client.post(f"{API}/wallets", json=body), body


def test_API_WAL_01_wallet_is_linked_after_proof_of_control(lab):
    ada, wallet = lab.login("ada.investor"), Account.create()
    r, body = _bind(ada, wallet)
    assert r.status_code == 201
    assert ada.get(f"{API}/investors/INV-0001/holding").json()["wallets"] == [wallet.address.lower()]
    assert ada.post(f"{API}/wallets", json=body).json()["error"] == "bad_challenge"  # one use


def test_API_WAL_02_signature_of_another_wallet_or_text_is_refused(lab):
    ada, wallet = lab.login("ada.investor"), Account.create()
    assert _bind(ada, wallet, signer=Account.create())[0].json()["error"] == "bad_signature"
    assert _bind(ada, wallet, text="something else")[0].json()["error"] == "bad_signature"
    ch = ada.post(f"{API}/wallets/challenge", json={"wallet": wallet.address}).json()
    r = ada.post(f"{API}/wallets", json={"nonce": ch["nonce"], "signature": "0x" + "ff" * 65})
    assert r.json()["error"] == "bad_signature"


def test_API_WAL_03_challenge_belongs_to_one_investor_and_expires(lab):
    ada, ben, wallet = lab.login("ada.investor"), lab.login("ben.investor"), Account.create()
    ch = ada.post(f"{API}/wallets/challenge", json={"wallet": wallet.address}).json()
    sig = wallet.sign_message(encode_defunct(text=ch["message"])).signature.hex()
    body = {"nonce": ch["nonce"], "signature": "0x" + sig.removeprefix("0x")}
    assert ben.post(f"{API}/wallets", json=body).json()["error"] == "bad_challenge"
    lab.clock.advance(301)
    assert ada.post(f"{API}/wallets", json=body).json()["error"] == "bad_challenge"


def test_API_WAL_04_wallet_cannot_be_linked_to_two_investors(lab):
    wallet = Account.create()
    assert _bind(lab.login("ada.investor"), wallet)[0].status_code == 201
    r, _ = _bind(lab.login("ben.investor"), wallet)
    assert (r.status_code, r.json()["error"]) == (409, "wallet_in_use")
    assert "INV-0001" not in r.text


def test_API_IN_09_test_database_is_local():
    assert URL == "" or "localhost" in URL or "127.0.0.1" in URL or "@postgres:" in URL

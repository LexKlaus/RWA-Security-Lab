"""KYC provider webhook (API-HOOK-xx; CTL-25, TM-012)."""

from __future__ import annotations

import json
import secrets

import pytest
from api_lab import API, lab, template
from app.services.auth import sign_webhook

URL = f"{API}/webhooks/kyc"


@pytest.fixture
def case(lab) -> str:
    r = lab.login("ada.investor").post(
        f"{API}/kyc-cases", json={"document_type": "passport", "document_number": "XF-0012345"}
    )
    return r.json()["case_id"]


def event(case_id: str, result: str = "passed", **extra) -> bytes:
    return json.dumps(
        {"event_id": "evt_" + secrets.token_hex(8), "case_id": case_id, "result": result, **extra}
    ).encode()


def send(lab, body: bytes, *, secret: str | None = None, ts: int | None = None, sig: str | None = None):
    ts = int(lab.clock.now) if ts is None else ts
    headers = {
        "x-kyc-timestamp": str(ts),
        "x-kyc-signature": (sig or sign_webhook(secret or lab.webhook_secret, ts, body)).encode(),
    }
    return lab.client().post(URL, content=body, headers=headers)


def status(lab, case_id: str) -> str:
    with lab.owner() as conn:
        return conn.execute("SELECT status FROM kyc_cases WHERE case_id = %s", (case_id,)).fetchone()[0]


def reasons(lab) -> list[str]:
    return [r[1] for r in lab.audit_rows("webhook.kyc") if r[2] == "denied"]


def test_API_HOOK_01_valid_event_records_the_result_but_approves_nobody(lab, case):
    assert send(lab, event(case)).json() == {"status": "recorded"}
    assert status(lab, case) == "provider_passed"
    officer = lab.login("compliance.one")
    r = officer.post(f"{API}/admin/kyc-cases/{case}/decision", json={"decision": "approve"})
    assert r.json()["status"] == "approved"


def test_API_HOOK_02_wrong_secret_altered_body_and_garbage_are_refused(lab, case):
    good = event(case, "failed")
    ts = int(lab.clock.now)
    sig = sign_webhook(lab.webhook_secret, ts, good)
    answers = [
        send(lab, good, secret="x" * 48),
        send(lab, good.replace(b"failed", b"passed"), sig=sig),
        send(lab, good, ts=ts + 1, sig=sig),  # timestamp is part of the signature
        send(lab, good, sig="v1="),
        send(lab, good, sig=sig.removeprefix("v1=")),
        send(lab, good, sig="é"),
    ]
    assert {(r.status_code, r.text) for r in answers} == {(401, answers[0].text)}
    assert status(lab, case) == "submitted"
    assert reasons(lab) == ["bad_signature"] * 6


@pytest.mark.parametrize("drop", ["x-kyc-timestamp", "x-kyc-signature"])
def test_API_HOOK_03_missing_headers_are_refused(lab, case, drop):
    body, ts = event(case), int(lab.clock.now)
    headers = {"x-kyc-timestamp": str(ts), "x-kyc-signature": sign_webhook(lab.webhook_secret, ts, body)}
    del headers[drop]
    assert lab.client().post(URL, content=body, headers=headers).status_code == 401
    assert reasons(lab) == ["missing_signature"]


@pytest.mark.parametrize(("offset", "code"), [(-301, 401), (301, 401), (-299, 200), (299, 200)])
def test_API_HOOK_04_time_window_is_five_minutes_both_ways(lab, case, offset, code):
    assert send(lab, event(case), ts=int(lab.clock.now) + offset).status_code == code


@pytest.mark.parametrize("ts", ["", "-1", "1e9", "١٢٣", "9" * 40])
def test_API_HOOK_05_malformed_timestamps_are_refused(lab, case, ts):
    r = lab.client().post(
        URL, content=event(case), headers={"x-kyc-timestamp": ts.encode(), "x-kyc-signature": "v1=00"}
    )
    assert r.status_code == 401


def test_API_HOOK_06_replayed_event_is_refused_inside_the_window(lab, case):
    body = event(case)
    assert send(lab, body).status_code == 200
    r = send(lab, body)
    assert (r.status_code, r.json()["error"]) == (409, "duplicate_event")
    # Re-signing with a new timestamp does not help: the event id was used.
    lab.clock.advance(200)
    assert send(lab, body).status_code == 409


def test_API_HOOK_07_result_cannot_be_changed_by_a_later_event(lab, case):
    assert send(lab, event(case, "failed")).status_code == 200
    r = send(lab, event(case, "passed"))
    assert (r.status_code, r.json()["error"]) == (409, "wrong_state")
    assert status(lab, case) == "provider_failed"


def test_API_HOOK_08_signed_but_malformed_events_are_refused(lab, case):
    for body in (
        b"not json",
        event(case, "maybe"),
        event(case, status="approved"),
        event("KYC-' OR 1=1--"),
        json.dumps({"case_id": case, "result": "passed"}).encode(),
    ):
        assert send(lab, body).status_code == 422
    assert status(lab, case) == "submitted"


def test_API_HOOK_09_secret_rotation_accepts_old_and_new_until_the_old_is_removed(lab, case):
    new = secrets.token_urlsafe(48)
    lab.platform.webhook_secrets = [new, lab.webhook_secret]
    assert send(lab, event("KYC-" + "0" * 16)).status_code == 409  # authenticated, no such case
    assert send(lab, event(case), secret=new).status_code == 200
    lab.platform.webhook_secrets = [new]
    assert send(lab, event(case)).status_code == 401


def test_API_HOOK_10_case_cannot_be_approved_without_a_provider_result(lab, case):
    officer = lab.login("compliance.one")
    url = f"{API}/admin/kyc-cases/{case}/decision"
    assert officer.post(url, json={"decision": "approve"}).json()["error"] == "wrong_state"
    send(lab, event(case, "failed"))
    assert officer.post(url, json={"decision": "approve"}).json()["error"] == "wrong_state"
    assert officer.post(url, json={"decision": "reject"}).json()["status"] == "rejected"


def test_API_HOOK_11_session_cookie_is_no_substitute_for_the_signature(lab, case):
    officer = lab.login("compliance.one")
    assert officer.post(URL, content=event(case)).status_code == 401

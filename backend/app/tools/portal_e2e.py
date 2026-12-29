"""Module 09 end-to-end checks through the portal's web server (E2E-P5-01..12).

Uses only the fictional demo accounts of this lab. The target is fixed to the Compose service ``portal``.
"""

from __future__ import annotations

import time

import httpx

from app.config import get_settings
from app.services.auth import TOTP_STEP, totp_at_step
from app.services.reference import platform_data
from app.tools.init_secrets import demo_credentials
from app.tools.kyc_provider_sim import send_result

PORTAL = "http://portal:8080"


class User:
    """Plain HTTP inside the Compose network, so the Secure cookie is carried by hand."""

    def __init__(self, name: str):
        self.name, self.http, self.headers = name, httpx.Client(base_url=PORTAL + "/api/v1", timeout=15), {}
        password, self.totp = demo_credentials()[name]
        self._session(self.http.post("/auth/login", json={"username": name, "password": password}))

    def _session(self, r: httpx.Response) -> None:
        if r.status_code != 200:
            raise SystemExit(f"sign-in of {self.name} failed: {r.status_code} {r.text}")
        self.headers = {
            "cookie": r.headers["set-cookie"].split(";")[0],
            "x-csrf-token": r.json()["csrf_token"],
        }

    def confirm(self) -> User:
        for _ in range(2):
            code = totp_at_step(self.totp, int(time.time()) // TOTP_STEP)
            r = self.post("/auth/mfa", {"code": code})
            if r.status_code == 200:
                self._session(r)
                return self
            time.sleep(TOTP_STEP - time.time() % TOTP_STEP + 0.5)  # code already used in this step
        raise SystemExit(f"one-time code of {self.name} refused: {r.text}")

    def get(self, path: str) -> httpx.Response:
        return self.http.get(path, headers=self.headers)

    def post(self, path: str, body: dict) -> httpx.Response:
        return self.http.post(path, json=body, headers=self.headers)


def main() -> None:
    failed = 0

    def check(test_id: str, what: str, ok: bool, info: object = "") -> None:
        nonlocal failed
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {test_id} {what}" + ("" if ok else f"  [{info}]"))

    page = httpx.get(PORTAL)
    csp = page.headers.get("content-security-policy", "")
    ok = page.status_code == 200 and "script-src 'self'" in csp and "unsafe" not in csp
    check("E2E-P5-01", "portal page is served with a strict content security policy", ok, csp)

    r = httpx.get(f"{PORTAL}/api/v1/investors")
    check(
        "E2E-P5-02",
        "API through the portal refuses a request without a session",
        r.status_code == 401,
        r.text,
    )

    ada, ben = User("ada.investor"), User("ben.investor")
    r = ada.post("/redemptions", {"units": "1000000"})
    check(
        "E2E-P5-03",
        "redemption without a one-time code is refused",
        r.json().get("error") == "mfa_required",
        r.text,
    )

    mine, other = ada.get("/investors/INV-0001/holding"), ada.get("/investors/INV-0002/holding")
    ok = mine.status_code == 200 and int(mine.json()["units"]) > 0 and other.status_code == 404
    check("E2E-P5-04", "investor sees the own holding and not that of another firm", ok, other.text)

    ada.confirm()
    red = ada.post("/redemptions", {"units": "1000000"}).json()
    ok = red.get("status") == "pending" and ben.get(f"/redemptions/{red['request_id']}").status_code == 404
    check("E2E-P5-05", "redemption request is stored and invisible to another investor", ok, red)

    issuer = User("issuer.one").confirm()
    url = f"/admin/redemptions/{red['request_id']}/decision"
    refused, decided = ada.post(url, {"decision": "approve"}), issuer.post(url, {"decision": "reject"})
    ok = refused.status_code == 403 and decided.json().get("status") == "rejected"
    check("E2E-P5-06", "only the issuer can decide the request", ok, (refused.text, decided.text))

    for old in ada.get("/kyc-cases").json():  # leftovers of an earlier interrupted run
        if old["status"] in ("submitted", "provider_passed"):
            User("compliance.one").confirm().post(
                f"/admin/kyc-cases/{old['case_id']}/decision", {"decision": "reject"}
            )
    case = ada.post("/kyc-cases", {"document_type": "passport", "document_number": "XF-0012345"}).json()
    forged = send_result(PORTAL, "wrong-secret-" * 4, case["case_id"], "passed")
    check(
        "E2E-P5-07", "KYC result with a forged signature is refused", forged.status_code == 401, forged.text
    )

    secret = get_settings().webhook_secret.get_secret_value()
    real = send_result(PORTAL, secret, case["case_id"], "passed")
    status = ada.get(f"/kyc-cases/{case['case_id']}").json()["status"]
    ok = real.status_code == 200 and status == "provider_passed"
    check("E2E-P5-08", "signed KYC result is recorded but does not approve the case", ok, (real.text, status))

    officer = User("compliance.one").confirm()
    r = officer.post(f"/admin/kyc-cases/{case['case_id']}/decision", {"decision": "approve"})
    check("E2E-P5-09", "compliance officer approves the case", r.json().get("status") == "approved", r.text)

    r = ada.post("/redemptions", {"units": "1", "investor_id": "INV-0002"})
    check("E2E-P5-10", "request naming another investor is refused", r.status_code == 422, r.text)

    auditor = User("auditor.one")
    result = auditor.get("/admin/audit/verify").json()
    actions = {(a["action"], a["target"]) for a in auditor.get("/admin/audit?limit=100").json()}
    ok = result["intact"] and ("redemption.request", red["request_id"]) in actions
    check("E2E-P5-11", "audit chain is intact and contains the operations", ok, result)

    ada.post("/auth/logout", {})
    r = ada.get("/auth/session")
    check("E2E-P5-12", "session is unusable after signing out", r.status_code == 401, r.text)

    accounts = len(platform_data()["users"])
    print(f"{12 - failed} passed, {failed} failed ({accounts} fictional accounts available)")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()

"""Simulated KYC provider: sends one signed result for a case to the local API (Module 09).

docker compose exec backend python -m app.tools.kyc_provider_sim --case KYC-0123456789abcdef --result passed
"""

from __future__ import annotations

import argparse
import json
import secrets
import time

import httpx

from app.api.routes_webhook import SIGNATURE_HEADER, TIMESTAMP_HEADER
from app.config import get_settings
from app.services.auth import sign_webhook

API = "http://127.0.0.1:8000"


def send_result(base_url: str, secret: str, case_id: str, result: str) -> httpx.Response:
    event = {"event_id": "evt_" + secrets.token_hex(12), "case_id": case_id, "result": result}
    body, ts = json.dumps(event).encode(), int(time.time())
    headers = {TIMESTAMP_HEADER: str(ts), SIGNATURE_HEADER: sign_webhook(secret, ts, body)}
    return httpx.post(f"{base_url}/api/v1/webhooks/kyc", content=body, headers=headers, timeout=10)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case", required=True)
    parser.add_argument("--result", choices=["passed", "failed"], default="passed")
    args = parser.parse_args()
    response = send_result(API, get_settings().webhook_secret.get_secret_value(), args.case, args.result)
    print(response.status_code, response.text)


if __name__ == "__main__":
    main()

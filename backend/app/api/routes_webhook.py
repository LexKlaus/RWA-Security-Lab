"""Inbound webhook of the simulated KYC provider (CTL-25, TM-012, API10:2023).

The signature covers the timestamp and the raw body and is checked before the body is parsed. A valid event
only records the provider's opinion; a compliance officer still has to approve the case.
"""

from __future__ import annotations

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError

from app.api.core import WEBHOOK, ApiError, Platform, audit, client_ip, get_platform
from app.api.schemas import KycEventIn, StatusOut
from app.services.auth import WebhookRejected, verify_webhook

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
TIMESTAMP_HEADER = "x-kyc-timestamp"
SIGNATURE_HEADER = "x-kyc-signature"


async def WebhookCaller(request: Request) -> bytes:  # noqa: N802 - used like Access(...) in signatures
    """Authenticates the provider and returns the verified raw body."""
    platform = get_platform(request)
    request.state.principal = WEBHOOK
    platform.limit("webhook-ip", client_ip(request), 60, 60)
    body = await request.body()
    try:
        verify_webhook(
            platform.webhook_secrets,
            request.headers.get(TIMESTAMP_HEADER),
            request.headers.get(SIGNATURE_HEADER),
            body,
            platform.clock(),
        )
    except WebhookRejected as exc:
        # The caller learns nothing about which check failed; the audit log does.
        raise ApiError(
            401, "webhook_rejected", "Webhook refused.", audit=("webhook.kyc", exc.reason)
        ) from None
    return body


@router.post("/kyc")
def kyc_event(
    request: Request,
    body: Annotated[bytes, Depends(WebhookCaller)],
    platform: Annotated[Platform, Depends(get_platform)],
) -> StatusOut:
    try:
        event = KycEventIn.model_validate_json(body)
    except ValidationError:
        raise ApiError(
            422, "invalid_event", "Event does not match the schema.", audit=("webhook.kyc", "schema")
        ) from None
    with platform.tx(WEBHOOK) as conn:
        try:
            conn.execute(
                "INSERT INTO webhook_events (event_id, received_at) VALUES (%s,%s)",
                (event.event_id, platform.now()),
            )
        except psycopg.errors.UniqueViolation:
            raise ApiError(
                409,
                "duplicate_event",
                "Event already processed.",
                audit=("webhook.kyc", f"replay {event.event_id}"),
            ) from None
        updated = conn.execute(
            "UPDATE kyc_cases SET status = %s, provider_at = %s WHERE case_id = %s AND status = 'submitted'",
            (
                "provider_passed" if event.result == "passed" else "provider_failed",
                platform.now(),
                event.case_id,
            ),
        ).rowcount
        if updated != 1:
            raise ApiError(
                409, "wrong_state", "No open case for this event.", audit=("webhook.kyc", event.case_id)
            )
        audit(conn, platform, WEBHOOK, request, "webhook.kyc", event.case_id, result=event.result)
    return StatusOut(status="recorded")

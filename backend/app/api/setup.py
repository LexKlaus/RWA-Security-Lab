"""Wires the Module 09 API into the FastAPI application: middleware, error handlers and routers."""

from __future__ import annotations

import logging
import threading
import uuid

import psycopg
from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from pydantic import ValidationError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api import routes_admin, routes_auth, routes_investor, routes_webhook
from app.api.core import ANONYMOUS, ApiError, Platform, audit, get_platform
from app.config import get_settings

logger = logging.getLogger("rwa_lab.api")
API_PREFIX = "/api/v1"
MAX_BODY = 16 * 1024

SECURITY_HEADERS = {
    "cache-control": "no-store",
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "cross-origin-resource-policy": "same-origin",
}


class ApiGuard:
    """Request id, body size limit (also for chunked bodies without a length) and response headers."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex  # always our own: a client-supplied id could forge log correlation
        scope.setdefault("state", {})["request_id"] = request_id

        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                extra = {**SECURITY_HEADERS, "x-request-id": request_id}
                message["headers"] = list(message.get("headers", [])) + [
                    (k.encode(), v.encode()) for k, v in extra.items()
                ]
            await send(message)

        body = b""
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            if len(body) > MAX_BODY:
                await error(413, "too_large", "Request body too large.")(scope, receive, send_with_headers)
                return
            if not message.get("more_body"):
                break
        sent = False

        async def replay() -> Message:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        try:
            await self.app(scope, replay, send_with_headers)
        except Exception as exc:  # noqa: BLE001
            # Type only, no traceback: exception text can contain SQL parameters, and those personal data.
            logger.error("unexpected error type=%s request_id=%s", type(exc).__name__, request_id)
            if started:
                raise ConnectionError("response aborted") from None
            await error(500, "internal", "Internal error.")(scope, receive, send_with_headers)


def error(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": message}, headers=headers)


def on_api_error(request: Request, exc: ApiError) -> JSONResponse:
    principal = getattr(request.state, "principal", ANONYMOUS)
    if exc.audit:
        action, target = exc.audit
        platform = get_platform(request)
        with platform.tx(principal) as conn:
            audit(conn, platform, principal, request, action, target, "denied", code=exc.code, **exc.detail)
    logger.info("refused code=%s status=%d request_id=%s", exc.code, exc.status, request.state.request_id)
    return error(exc.status, exc.code, exc.message, exc.headers)


def on_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's default answer repeats the submitted values, for example a password or document number."""
    # Names of unknown fields are chosen by the caller, so they are not repeated either.
    errors = [e for e in exc.errors() if e["type"] != "extra_forbidden"]
    fields = sorted({".".join(str(p) for p in e["loc"] if isinstance(p, str)) for e in errors})
    return JSONResponse(
        status_code=422,
        content={"error": "invalid_input", "message": "Request does not match the schema.", "fields": fields},
    )


def on_unavailable(request: Request, exc: Exception) -> JSONResponse:
    logger.error("backend unavailable: %s", type(exc).__name__)
    return error(503, "unavailable", "Service temporarily unavailable.")


class NotConfigured(Exception):
    pass


def lazy_platform():
    """Build the platform on first use, so health checks still answer when the API is not configured."""
    lock, holder = threading.Lock(), []

    def get() -> Platform:
        with lock:
            if not holder:
                try:
                    holder.append(Platform(get_settings()))
                except (RuntimeError, ValidationError) as exc:
                    raise NotConfigured(type(exc).__name__) from None
            return holder[0]

    return get


def install(app: FastAPI, platform: Platform | None = None) -> FastAPI:
    app.state.platform = (lambda: platform) if platform else lazy_platform()
    api = APIRouter(prefix=API_PREFIX)
    for module in (routes_auth, routes_investor, routes_admin, routes_webhook):
        api.include_router(module.router)
    app.include_router(api)
    app.add_middleware(ApiGuard)
    app.add_exception_handler(ApiError, on_api_error)
    app.add_exception_handler(RequestValidationError, on_validation_error)
    for kind in (PoolTimeout, psycopg.OperationalError, NotConfigured):
        app.add_exception_handler(kind, on_unavailable)
    return app

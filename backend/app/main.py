"""RWA Security Lab API - Phase 1 skeleton.

Only liveness and environment-readiness endpoints exist in Phase 1. Business endpoints (asset
registry, KYC, issuance, redemption) are added in later phases; see ROADMAP.md.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

import httpx
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.config import Settings, get_settings

logger = logging.getLogger("rwa_lab.health")

app = FastAPI(
    title="RWA Security Lab API",
    version="0.1.0",
    description="Simulated, educational RWA tokenization platform. All data is fictional.",
)


@app.get("/health/live", tags=["health"])
def live() -> dict[str, str]:
    return {"status": "ok"}


def _rpc_chain_id(rpc_url: str) -> int:
    payload = {"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}
    resp = httpx.post(rpc_url, json=payload, timeout=2.0)
    resp.raise_for_status()
    return int(resp.json()["result"], 16)


def _db_ok(database_url: str) -> bool:
    import psycopg

    with psycopg.connect(database_url, connect_timeout=2) as conn:
        return conn.execute("SELECT 1").fetchone() == (1,)


def settings_or_none() -> Settings | None:
    """Load settings for readiness without letting a validation error become an HTTP 500.

    Only the names of the invalid settings and the guard's own messages are logged; pydantic's input values
    are left out because they can contain the database password.
    """
    try:
        return get_settings()
    except ValidationError as exc:
        problems = [
            f"{'.'.join(str(p) for p in err['loc']) or 'settings'}: {err['msg']}"
            for err in exc.errors(include_input=False, include_url=False)
        ]
        logger.error("Invalid lab settings (CTL-33 guard): %s", "; ".join(problems))
        return None


@app.get(
    "/health/ready",
    tags=["health"],
    responses={503: {"description": "Settings are invalid; see the server log for which setting"}},
)
def ready(settings: Annotated[Settings | None, Depends(settings_or_none)]) -> Any:
    """Readiness: the node answers with the expected lab chain id and the database is reachable.

    Error details are deliberately generic so that internal hostnames and driver messages are not leaked.
    If the settings fail validation (for example a non-local database URL), the answer is a generic 503.
    """
    if settings is None:
        return JSONResponse(status_code=503, content={"status": "error", "checks": {"config": "invalid"}})

    checks: dict[str, str] = {}
    try:
        chain_id = _rpc_chain_id(settings.rpc_url)
        checks["chain"] = "ok" if chain_id == settings.expected_chain_id else "unexpected_chain_id"
    except Exception:  # noqa: BLE001 - readiness must not crash; detail is logged in later phases
        checks["chain"] = "unreachable"

    db_url = settings.database_url.get_secret_value()
    if not db_url:
        checks["database"] = "not_configured"
    else:
        try:
            checks["database"] = "ok" if _db_ok(db_url) else "error"
        except Exception:  # noqa: BLE001
            checks["database"] = "unreachable"

    status = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    return {"status": status, "checks": checks}

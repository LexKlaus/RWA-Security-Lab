"""Health endpoint tests (ENV-BE-1x). External dependencies are stubbed; no network access is made."""

from fastapi.testclient import TestClient

import app.main as main
from app.config import Settings, get_settings


def _client(settings: Settings) -> TestClient:
    main.app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(main.app)


def test_ENV_BE_10_live():
    assert _client(Settings()).get("/health/live").json() == {"status": "ok"}


def test_ENV_BE_11_ready_ok(monkeypatch):
    monkeypatch.setattr(main, "_rpc_chain_id", lambda url: 31337)
    monkeypatch.setattr(main, "_db_ok", lambda url: True)
    body = _client(Settings(database_url="postgresql://u:p@postgres/x")).get("/health/ready").json()
    assert body == {"status": "ok", "checks": {"chain": "ok", "database": "ok"}}


def test_ENV_BE_12_ready_flags_wrong_chain(monkeypatch):
    monkeypatch.setattr(main, "_rpc_chain_id", lambda url: 1)
    monkeypatch.setattr(main, "_db_ok", lambda url: True)
    body = _client(Settings(database_url="postgresql://u:p@postgres/x")).get("/health/ready").json()
    assert body["status"] == "degraded"
    assert body["checks"]["chain"] == "unexpected_chain_id"


def test_ENV_BE_13_ready_does_not_leak_error_detail(monkeypatch):
    def boom(url):
        raise RuntimeError("connection to postgres:5432 failed: password authentication failed for user u")

    monkeypatch.setattr(main, "_rpc_chain_id", lambda url: 31337)
    monkeypatch.setattr(main, "_db_ok", boom)
    resp = _client(Settings(database_url="postgresql://u:p@postgres/x")).get("/health/ready")
    assert "password" not in resp.text
    assert resp.json()["checks"]["database"] == "unreachable"

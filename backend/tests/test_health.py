"""Health endpoint tests (ENV-BE-1x). External dependencies are stubbed; no network access is made."""

import logging

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.config import Settings, get_settings


def _client(settings: Settings) -> TestClient:
    main.app.dependency_overrides[main.settings_or_none] = lambda: settings
    return TestClient(main.app)


@pytest.fixture
def real_settings_client(monkeypatch):
    """Client that loads settings from the environment, as in Compose (no dependency override)."""
    main.app.dependency_overrides.clear()
    get_settings.cache_clear()
    for var in ("LAB_DATABASE_URL", "LAB_DB_HOST", "LAB_DB_PASSWORD", "LAB_RPC_URL", "LAB_ENVIRONMENT"):
        monkeypatch.delenv(var, raising=False)
    yield TestClient(main.app, raise_server_exceptions=False)
    get_settings.cache_clear()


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


@pytest.mark.parametrize(
    "env",
    [
        # Phase 1 failure mode on Windows: special characters pasted unencoded into the URL.
        {"LAB_DATABASE_URL": "postgresql://rwa_lab:pa#ss/w@rd@postgres:5432/rwa_lab"},
        {"LAB_DATABASE_URL": "postgresql://u:p@db.example.com:5432/x"},
        {"LAB_DB_HOST": "db.example.com", "LAB_DB_PASSWORD": "pw"},
        {"LAB_RPC_URL": "https://eth.example.org"},
    ],
)
def test_ENV_BE_14_ready_returns_generic_503_on_bad_settings(real_settings_client, monkeypatch, caplog, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    with caplog.at_level(logging.ERROR, logger="rwa_lab.health"):
        resp = real_settings_client.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json() == {"status": "error", "checks": {"config": "invalid"}}
    # Neither the response nor the log may carry the password or the offending value.
    for secret in ("pa#ss", "w@rd", "db.example.com", "eth.example.org"):
        assert secret not in resp.text
        assert secret not in caplog.text
    assert "Invalid lab settings" in caplog.text


def test_ENV_BE_15_ready_works_with_special_character_password_from_parts(real_settings_client, monkeypatch):
    seen = {}
    monkeypatch.setenv("LAB_DB_HOST", "postgres")
    monkeypatch.setenv("LAB_DB_PASSWORD", "p@ss#w/rd:?%&=")
    monkeypatch.setattr(main, "_rpc_chain_id", lambda url: 31337)
    monkeypatch.setattr(main, "_db_ok", lambda url: seen.setdefault("url", url) is not None)
    body = real_settings_client.get("/health/ready").json()
    assert body == {"status": "ok", "checks": {"chain": "ok", "database": "ok"}}
    assert seen["url"].startswith("postgresql://rwa_lab:p%40ss%23w%2Frd%3A%3F%25%26%3D@postgres:5432/")


def test_ENV_BE_16_live_unaffected_by_invalid_settings(real_settings_client, monkeypatch):
    monkeypatch.setenv("LAB_DATABASE_URL", "postgresql://u:p@db.example.com/x")
    assert real_settings_client.get("/health/live").json() == {"status": "ok"}

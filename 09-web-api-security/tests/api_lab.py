"""Test environment for the Module 09 tests: a real PostgreSQL, the restricted API role, a controllable clock.

Test modules import the ``lab`` and ``template`` fixtures from here (not from a conftest.py, because the Module 04
tests import their own module of that name). Each test gets its own database, copied from a template that was
migrated and seeded once, so tests cannot influence each other. Without ``LAB_TEST_DATABASE_URL`` they are skipped
and reported as skipped, never passed.
"""

from __future__ import annotations

import base64
import os
import secrets
import uuid
from dataclasses import dataclass, field

import psycopg
import pytest
from app.api.core import Platform
from app.api.setup import install
from app.config import Settings, _check_local_db_url
from app.crypto.fieldenc import FieldCipher, parse_key
from app.db.migrate import apply_migrations, provision_app_role, seed, seed_demo_users
from app.services import auth
from app.services.auth import TOTP_STEP, totp_at_step
from app.services.reference import platform_data
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict

URL = os.environ.get("LAB_TEST_DATABASE_URL", "")
START = 1_798_560_000.0
API = "/api/v1"
PORTAL = "http://127.0.0.1:8080"


@dataclass
class Clock:
    now: float = START

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@dataclass
class Template:
    name: str
    role: str
    role_password: str
    data_key: str
    credentials: dict = field(repr=False)


def _admin(db: str | None = None) -> psycopg.Connection:
    return psycopg.connect(URL, autocommit=True, **({"dbname": db} if db else {}))


@pytest.fixture(scope="session")
def template():
    if not URL:
        pytest.skip("LAB_TEST_DATABASE_URL not set (no local PostgreSQL)")
    _check_local_db_url(URL)  # the CTL-33 guard applies to the test database too
    # Cheap hashing for speed only; API-AUTH-19 checks the real parameters.
    production_hasher, auth._hasher = auth._hasher, PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)
    tag = uuid.uuid4().hex[:10]
    t = Template(
        name=f"api_tpl_{tag}",
        role=f"api_role_{tag}",
        role_password=secrets.token_hex(16),
        data_key=base64.b64encode(secrets.token_bytes(32)).decode(),
        credentials={
            u["username"]: (secrets.token_urlsafe(12), secrets.token_bytes(20)) for u in platform_data()["users"]
        },
    )
    cipher = FieldCipher({1: parse_key(t.data_key)}, 1)
    with _admin() as admin:
        admin.execute(f"CREATE DATABASE {t.name}")
        with psycopg.connect(URL, dbname=t.name) as conn:
            apply_migrations(conn, cipher)
            seed(conn, cipher)
            provision_app_role(conn, t.role_password, t.role)
            seed_demo_users(conn, cipher, t.credentials)
        yield t
        admin.execute(f"DROP DATABASE {t.name} WITH (FORCE)")
        admin.execute(f"DROP ROLE {t.role}")
    auth._hasher = production_hasher


class Lab:
    """One isolated API instance with its database, plus helpers to act as the fictional users."""

    def __init__(self, template: Template, db: str):
        self.template, self.db, self.clock = template, db, Clock()
        info = conninfo_to_dict(URL)
        host = info.get("host", "localhost")
        self.webhook_secret = secrets.token_urlsafe(48)
        self.settings = Settings(
            environment="test",
            database_url=(
                f"postgresql://{template.role}:{template.role_password}@{host}:{info.get('port', 5432)}/{db}"
            ),
            data_key=template.data_key,
            webhook_secret=self.webhook_secret,
        )
        self.platform = Platform(self.settings, clock=self.clock)
        self.app = install(FastAPI(), self.platform)
        self.cipher = self.platform.cipher

    def client(self) -> TestClient:
        return TestClient(self.app, base_url="https://testserver", raise_server_exceptions=False)

    def code(self, username: str, offset: int = 0) -> str:
        return totp_at_step(self.template.credentials[username][1], int(self.clock.now) // TOTP_STEP + offset)

    def login(self, username: str, mfa: bool = True) -> TestClient:
        """Sign in through the real endpoints. The CSRF token is then sent like the portal sends it."""
        c = self.client()
        body = {"username": username, "password": self.template.credentials[username][0]}
        r = c.post(f"{API}/auth/login", json=body)
        assert r.status_code == 200, r.text
        c.headers["x-csrf-token"] = r.json()["csrf_token"]
        if mfa:
            r = c.post(f"{API}/auth/mfa", json={"code": self.code(username)})
            assert r.status_code == 200, r.text
            c.headers["x-csrf-token"] = r.json()["csrf_token"]
        return c

    def owner(self) -> psycopg.Connection:
        """Direct database access as the owner, to inspect what was stored or to simulate tampering."""
        return _admin(self.db)

    def audit_rows(self, action: str) -> list[tuple]:
        with self.owner() as conn:
            return conn.execute(
                "SELECT actor, target, outcome, detail FROM audit_log WHERE action = %s ORDER BY id", (action,)
            ).fetchall()


@pytest.fixture
def lab(template):
    db = f"api_t_{uuid.uuid4().hex[:12]}"
    with _admin() as admin:
        admin.execute(f"CREATE DATABASE {db} TEMPLATE {template.name}")
        instance = Lab(template, db)
        yield instance
        instance.platform.close()
        admin.execute(f"DROP DATABASE {db} WITH (FORCE)")

"""Tests for the local-only environment guard (control CTL-33). Test IDs ENV-BE-*."""

import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import ValidationError

from app.config import Settings

# Characters that broke the Phase 1 Compose-built URL, plus the rest of the URL-reserved set.
NASTY_PASSWORDS = ["p@ss", "a#b", "a/b", "a:b", "a?b", "100%", "a b", "x&y=z", "é€", "@#/:?%&=+ []!$'()*,;"]


def test_ENV_BE_01_defaults_are_local():
    s = Settings()
    assert s.rpc_url.startswith("http://127.0.0.1")
    assert s.expected_chain_id == 31337


@pytest.mark.parametrize(
    "url",
    [
        "https://mainnet.infura.io/v3/placeholder",
        "https://eth.example.org",
        "http://10.0.0.5:8545",
        "http://anvil.attacker.example:8545",
    ],
)
def test_ENV_BE_02_rejects_non_local_rpc(url):
    with pytest.raises(ValidationError):
        Settings(rpc_url=url)


@pytest.mark.parametrize("chain_id", [1, 10, 137, 8453, 11155111])
def test_ENV_BE_03_rejects_public_chain_ids(chain_id):
    with pytest.raises(ValidationError):
        Settings(expected_chain_id=chain_id)


def test_ENV_BE_04_rejects_remote_database():
    with pytest.raises(ValidationError):
        Settings(database_url="postgresql://u:p@db.example.com:5432/x")


def test_ENV_BE_05_accepts_compose_services():
    s = Settings(rpc_url="http://anvil:8545", database_url="postgresql://u:p@postgres:5432/rwa_lab")
    assert s.database_url.get_secret_value().endswith("rwa_lab")


def test_ENV_BE_06_database_url_not_exposed_in_repr():
    s = Settings(database_url="postgresql://u:supersecret@postgres:5432/rwa_lab")
    assert "supersecret" not in repr(s)


def test_ENV_BE_07_rejects_non_lab_environment_name():
    with pytest.raises(ValidationError):
        Settings(environment="production")


@pytest.mark.parametrize("password", NASTY_PASSWORDS)
def test_ENV_BE_20_db_parts_accept_any_password_and_libpq_reads_it_back(password):
    s = Settings(db_host="postgres", db_password=password)
    parsed = conninfo_to_dict(s.database_url.get_secret_value())
    assert parsed["password"] == password
    assert parsed["host"] == "postgres"
    assert parsed["user"] == "rwa_lab"
    assert parsed["dbname"] == "rwa_lab"
    assert parsed["port"] == "5432"


@pytest.mark.parametrize("password", NASTY_PASSWORDS)
def test_ENV_BE_21_db_password_not_exposed_in_repr(password):
    s = Settings(db_host="postgres", db_password=password + "-SECRET")
    assert "SECRET" not in repr(s)
    assert "SECRET" not in str(s.model_dump())


@pytest.mark.parametrize(
    "host", ["db.example.com", "10.0.0.5", "postgres:5432", "u@postgres", "postgres,db.example.com", ""]
)
def test_ENV_BE_22_db_parts_reject_non_local_host(host):
    with pytest.raises(ValidationError):
        Settings(db_host=host, db_password="pw")


@pytest.mark.parametrize(
    "url",
    [
        # libpq honours ?host= / ?hostaddr= / ?service= over the authority part; urlparse does not see them.
        "postgresql://u:p@postgres/x?host=db.example.com",
        "postgresql://u:p@postgres/x?hostaddr=203.0.113.7",
        "postgresql://u:p@postgres/x?service=prod",
        # Two '@': urlparse sees host 'postgres', libpq sees 'db.example.com@postgres'.
        "postgresql://u:x@db.example.com@postgres/x",
        "postgresql://u:pa#ss@postgres/x",
        "mysql://u:p@postgres/x",
        "host=db.example.com dbname=x",
    ],
)
def test_ENV_BE_23_database_url_rejects_ambiguous_or_redirecting_urls(url):
    with pytest.raises(ValidationError):
        Settings(database_url=url)


def test_ENV_BE_24_guard_bypass_is_real_in_libpq():
    """Evidence for ENV-BE-23: libpq really would connect to the query-string host."""
    assert conninfo_to_dict("postgresql://u:p@postgres/x?host=db.example.com")["host"] == "db.example.com"


def test_ENV_BE_25_database_url_accepts_encoded_password_and_allowed_params():
    url = "postgresql://u:a%23b%2Fc%40d@postgres:5432/x?sslmode=disable&connect_timeout=2"
    s = Settings(database_url=url)
    assert conninfo_to_dict(s.database_url.get_secret_value())["password"] == "a#b/c@d"


def test_ENV_BE_26_url_and_parts_together_are_rejected():
    with pytest.raises(ValidationError):
        Settings(database_url="postgresql://u:p@postgres/x", db_host="postgres", db_password="pw")


def test_ENV_BE_27_guard_errors_do_not_echo_the_password():
    with pytest.raises(ValidationError) as exc:
        Settings(database_url="postgresql://u:TOPSECRET@db.example.com/x")
    msgs = " ".join(e["msg"] for e in exc.value.errors())
    assert "TOPSECRET" not in msgs

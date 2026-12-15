"""Tests for the local-only environment guard (control CTL-33). Test IDs ENV-BE-*."""

import pytest
from pydantic import ValidationError

from app.config import Settings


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

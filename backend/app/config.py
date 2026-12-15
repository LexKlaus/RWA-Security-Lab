"""Environment-based configuration with a local-only guard.

Security control CTL-33 (see docs/control-matrix): the lab must never talk to a public blockchain
or a remote database. Settings are validated at start-up and the process refuses to start if the
configuration points anywhere other than the local lab environment. This is a defence against
misconfiguration, not against a malicious operator who can edit the code.
"""

from __future__ import annotations

from functools import lru_cache
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Hostnames that resolve to the local machine or to services on the private Compose network.
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "anvil", "anvil-b", "postgres", "redis"})
LAB_CHAIN_IDS = frozenset({31337, 31338})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LAB_", env_file=None, extra="ignore")

    environment: str = Field(default="local")
    rpc_url: str = Field(default="http://127.0.0.1:8545")
    expected_chain_id: int = Field(default=31337)
    database_url: SecretStr = Field(default=SecretStr(""))

    @field_validator("environment")
    @classmethod
    def _local_only_environment(cls, v: str) -> str:
        if v not in {"local", "ci", "test"}:
            raise ValueError("LAB_ENVIRONMENT must be one of: local, ci, test")
        return v

    @field_validator("rpc_url")
    @classmethod
    def _local_rpc_only(cls, v: str) -> str:
        parsed = urlparse(v)
        if parsed.scheme not in {"http", "https", "ws", "wss"}:
            raise ValueError("LAB_RPC_URL must be an http(s) or ws(s) URL")
        if (parsed.hostname or "") not in LOCAL_HOSTS:
            raise ValueError("LAB_RPC_URL must point to a local lab node (localhost or Compose service)")
        return v

    @field_validator("expected_chain_id")
    @classmethod
    def _lab_chain_only(cls, v: int) -> int:
        if v not in LAB_CHAIN_IDS:
            raise ValueError(f"LAB_EXPECTED_CHAIN_ID must be one of {sorted(LAB_CHAIN_IDS)}")
        return v

    @field_validator("database_url")
    @classmethod
    def _local_db_only(cls, v: SecretStr) -> SecretStr:
        raw = v.get_secret_value()
        if raw and (urlparse(raw).hostname or "") not in LOCAL_HOSTS:
            raise ValueError("LAB_DATABASE_URL must point to the local lab database")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()

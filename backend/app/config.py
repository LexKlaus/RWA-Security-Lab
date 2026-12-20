"""Environment-based configuration with a local-only guard.

Security control CTL-33 (see docs/control-matrix): the lab must never talk to a public blockchain
or a remote database. Settings are validated when they are loaded; invalid settings make
``get_settings()`` raise, and ``/health/ready`` then reports a generic configuration error. This is a
defence against misconfiguration, not against a malicious operator who can edit the code.

Database settings can be given in two ways (never both):

* As separate parts: ``LAB_DB_HOST``, ``LAB_DB_PORT``, ``LAB_DB_NAME``, ``LAB_DB_USER``,
  ``LAB_DB_PASSWORD``. The connection URL is built here and every part is percent-encoded, so a
  password may contain any character (``@ # / : ? %`` and so on). This is what docker-compose.yml uses.
* As one URL in ``LAB_DATABASE_URL``. The caller is responsible for percent-encoding the password.

Either way, the final URL is checked the way libpq would read it, not only the way Python's
``urlparse`` reads it, because the two disagree on some inputs (see ``_check_local_db_url``).
"""

from __future__ import annotations

from functools import lru_cache
from urllib.parse import parse_qsl, quote, urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Hostnames that resolve to the local machine or to services on the private Compose network.
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "anvil", "anvil-b", "postgres", "redis"})
LAB_CHAIN_IDS = frozenset({31337, 31338})
DB_URL_SCHEMES = frozenset({"postgresql", "postgres"})
# Query parameters allowed in LAB_DATABASE_URL. libpq also accepts host, hostaddr, service, ... in the
# query string, and those silently override the host in the authority part, so anything not listed is refused.
DB_URL_ALLOWED_PARAMS = frozenset({"sslmode", "connect_timeout", "application_name"})


def _check_local_db_url(raw: str) -> None:
    """Raise ValueError unless ``raw`` unambiguously points to the local lab database.

    Error messages never include the URL, because it contains the password.
    """
    parsed = urlparse(raw)
    if parsed.scheme not in DB_URL_SCHEMES:
        raise ValueError("LAB_DATABASE_URL must be a postgresql:// URL")
    # urlparse splits user info at the LAST '@', libpq at the FIRST one. With more than one '@' the two
    # parsers can see different hosts, so an unencoded '@' (encode it as %40) is refused.
    if parsed.netloc.count("@") > 1:
        raise ValueError("LAB_DATABASE_URL user name or password contains an unencoded '@' (use %40)")
    if parsed.fragment or "#" in raw:
        raise ValueError("LAB_DATABASE_URL contains an unencoded '#' (use %23)")
    if (parsed.hostname or "") not in LOCAL_HOSTS:
        raise ValueError(
            "LAB_DATABASE_URL must point to the local lab database (if the password has special "
            "characters, percent-encode it or use LAB_DB_PASSWORD instead)"
        )
    params = {k for k, _ in parse_qsl(parsed.query, keep_blank_values=True)}
    if params - DB_URL_ALLOWED_PARAMS:
        raise ValueError(f"LAB_DATABASE_URL query parameters are limited to {sorted(DB_URL_ALLOWED_PARAMS)}")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LAB_", env_file=None, extra="ignore")

    environment: str = Field(default="local")
    rpc_url: str = Field(default="http://127.0.0.1:8545")
    expected_chain_id: int = Field(default=31337)
    database_url: SecretStr = Field(default=SecretStr(""))

    # Separate database parts (preferred). Used only when db_password is set.
    db_host: str = Field(default="localhost")
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str = Field(default="rwa_lab", min_length=1)
    db_user: str = Field(default="rwa_lab", min_length=1)
    db_password: SecretStr = Field(default=SecretStr(""))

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

    @field_validator("db_host")
    @classmethod
    def _local_db_host_only(cls, v: str) -> str:
        # Exact match only: no ports, user info, or lists of hosts smuggled into the host field.
        if v.lower() not in LOCAL_HOSTS:
            raise ValueError("LAB_DB_HOST must be the local lab database (localhost or the Compose service)")
        return v.lower()

    @field_validator("database_url")
    @classmethod
    def _local_db_only(cls, v: SecretStr) -> SecretStr:
        raw = v.get_secret_value()
        if raw:
            _check_local_db_url(raw)
        return v

    @model_validator(mode="after")
    def _build_database_url_from_parts(self) -> Settings:
        password = self.db_password.get_secret_value()
        if not password:
            return self
        if self.database_url.get_secret_value():
            raise ValueError("Set either LAB_DATABASE_URL or the LAB_DB_* parts, not both")
        host = f"[{self.db_host}]" if ":" in self.db_host else self.db_host
        url = (
            f"postgresql://{quote(self.db_user, safe='')}:{quote(password, safe='')}"
            f"@{host}:{self.db_port}/{quote(self.db_name, safe='')}"
        )
        _check_local_db_url(url)  # defence in depth: the built URL passes the same guard
        self.database_url = SecretStr(url)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

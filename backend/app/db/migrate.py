"""Ordered SQL migrations, the fictional seed, and the least-privilege database role of the API.

Usage (inside the one-shot ``migrate`` service, which holds the owner credentials the API never sees):

    python -m app.db.migrate                 # apply pending migrations
    python -m app.db.migrate --seed          # ... and load the fictional reference data
    python -m app.db.migrate --app-role      # ... and create or update the API's restricted role
    python -m app.db.migrate --demo-users    # ... and create the fictional portal accounts

The database URL comes from the same validated settings as the API, so the CTL-33 local-only guard applies.
"""

from __future__ import annotations

import argparse
import os
import uuid
from pathlib import Path

import psycopg
from psycopg import sql

from app.crypto.fieldenc import FieldCipher, aad, parse_key
from app.services.auth import hash_password
from app.services.identity import identity_ref, new_salt
from app.services.reference import bonds_data, investors_data, platform_data

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
ENCRYPT_BEFORE = "0003_phase5_encrypt_pii_and_rls.sql"
APP_ROLE = "rwa_app"

# Everything the API may do (CTL-22, TM-047). Row-level security narrows this further. No DELETE anywhere, no
# UPDATE on the audit log, and column-level UPDATE so that, for example, a role or password cannot be changed.
APP_GRANTS = (
    ("SELECT", "organisations"),
    ("SELECT, INSERT", "investors"),
    ("SELECT, INSERT", "investor_wallets"),
    ("SELECT, INSERT, UPDATE (used_at)", "wallet_challenges"),
    ("SELECT", "register_holdings"),
    ("SELECT, UPDATE (eligible, haircut_bps)", "assets"),
    ("SELECT, INSERT, UPDATE (status, decided_by, decided_at)", "asset_changes"),
    ("SELECT", "custody_book"),
    ("SELECT, UPDATE (totp_last_step, failed_logins, locked_until)", "users"),
    ("SELECT, INSERT, UPDATE (last_seen_at, revoked_at)", "sessions"),
    ("SELECT, INSERT, UPDATE (status, provider_at, decided_at, decided_by)", "kyc_cases"),
    ("SELECT, INSERT", "webhook_events"),
    ("SELECT, INSERT, UPDATE (status, decided_by, decided_at)", "redemption_requests"),
    ("SELECT, INSERT", "audit_log"),
)


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql"))


def _add_organisations(conn: psycopg.Connection) -> None:
    for o in platform_data()["organisations"]:
        conn.execute(
            "INSERT INTO organisations (org_id, name, kind) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            (o["org_id"], o["name"], o["kind"]),
        )


def encrypt_existing_investors(conn: psycopg.Connection, cipher: FieldCipher | None) -> int:
    """Encrypt rows written before Phase 5 (runs inside the transaction of migration 0003)."""
    rows = conn.execute(
        "SELECT investor_id, legal_name, date_of_birth::text, identity_salt FROM investors"
        " WHERE legal_name_enc IS NULL"
    ).fetchall()
    if rows and cipher is None:
        raise RuntimeError("investor rows need encrypting: set LAB_DATA_KEY before applying this migration")
    if rows:
        _add_organisations(conn)
    orgs = platform_data()["investor_orgs"]
    for inv, name, dob, salt in rows:
        conn.execute(
            "UPDATE investors SET org_id=%s, legal_name_enc=%s, date_of_birth_enc=%s, identity_salt_enc=%s"
            " WHERE investor_id=%s",
            (
                orgs.get(inv, "ORG-UNASSIGNED"),
                cipher.encrypt(name, aad("investors", "legal_name", inv)),
                cipher.encrypt(dob, aad("investors", "date_of_birth", inv)),
                cipher.encrypt(bytes(salt), aad("investors", "identity_salt", inv)),
                inv,
            ),
        )
    return len(rows)


def apply_migrations(conn: psycopg.Connection, cipher: FieldCipher | None = None) -> list[str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations"
        " (name text PRIMARY KEY, applied_at timestamptz DEFAULT now())"
    )
    conn.commit()
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    applied = []
    for f in migration_files():
        if f.name in done:
            continue
        with conn.transaction():
            if f.name == ENCRYPT_BEFORE:
                encrypt_existing_investors(conn, cipher)
            conn.execute(f.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
        applied.append(f.name)
    return applied


def seed(conn: psycopg.Connection, cipher: FieldCipher) -> dict[str, int]:
    """Insert fictional reference data. Idempotent: existing rows are left alone."""
    bonds, people = bonds_data(), investors_data()
    orgs = platform_data()["investor_orgs"]
    with conn.transaction():
        _add_organisations(conn)
        for a in bonds["assets"]:
            conn.execute(
                "INSERT INTO assets (code, name, issuer_name, maturity, coupon_bps, eligible, haircut_bps,"
                " reference_price_pct_e4) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (code) DO NOTHING",
                (
                    a["code"],
                    a["name"],
                    a["issuer_name"],
                    a["maturity"],
                    a["coupon_bps"],
                    a["eligible"],
                    a["haircut_bps"],
                    a["reference_price_pct_e4"],
                ),
            )
        for p in bonds["custody_book"]:
            conn.execute(
                "INSERT INTO custody_book (position_code, asset_code, account_code, quantity)"
                " VALUES (%s,%s,%s,%s) ON CONFLICT (position_code) DO NOTHING",
                (p["position_code"], p["asset_code"], p["account_code"], p["quantity"]),
            )
        for inv in people["investors"]:
            insert_investor(conn, cipher, org_id=orgs[inv["investor_id"]], **inv)
    return {
        t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]  # noqa: S608 - fixed table names
        for t in ("assets", "custody_book", "investors")
    }


def insert_investor(
    conn: psycopg.Connection,
    cipher: FieldCipher,
    *,
    investor_id: str,
    org_id: str,
    legal_name: str,
    date_of_birth: str,
    country_code: int,
    investor_type: str,
) -> None:
    """The only place that writes investor personal data: always encrypted, always bound to the record."""
    salt = new_salt()
    conn.execute(
        "INSERT INTO investors (investor_id, org_id, legal_name_enc, date_of_birth_enc, country_code,"
        " investor_type, identity_salt_enc, identity_ref) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
        " ON CONFLICT (investor_id) DO NOTHING",
        (
            investor_id,
            org_id,
            cipher.encrypt(legal_name, aad("investors", "legal_name", investor_id)),
            cipher.encrypt(date_of_birth, aad("investors", "date_of_birth", investor_id)),
            country_code,
            investor_type,
            cipher.encrypt(salt, aad("investors", "identity_salt", investor_id)),
            identity_ref(investor_id, salt),
        ),
    )


def provision_app_role(conn: psycopg.Connection, password: str, role: str = APP_ROLE) -> None:
    """Create or update the API's login role: not the owner, no superuser, no BYPASSRLS, explicit grants."""
    if not password:
        raise ValueError("the application role needs a password")
    ident = sql.Identifier(role)
    schema = sql.Identifier(conn.execute("SELECT current_schema()").fetchone()[0])
    with conn.transaction():
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
        verb = sql.SQL("ALTER" if exists else "CREATE")
        conn.execute(
            sql.SQL(
                "{} ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD {}"
            ).format(verb, ident, sql.Literal(password))
        )
        conn.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA {} FROM {}").format(schema, ident))
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(schema, ident))
        for privileges, table in APP_GRANTS:
            conn.execute(
                sql.SQL("GRANT {} ON {} TO {}").format(sql.SQL(privileges), sql.Identifier(table), ident)
            )


def seed_demo_users(
    conn: psycopg.Connection, cipher: FieldCipher, credentials: dict[str, tuple[str, bytes]]
) -> int:
    """Create the fictional portal accounts. ``credentials`` maps user name to (password, TOTP secret)."""
    data = platform_data()
    created = 0
    with conn.transaction():
        for u in data["users"]:
            password, totp_secret = credentials[u["username"]]
            if conn.execute("SELECT 1 FROM users WHERE username = %s", (u["username"],)).fetchone():
                continue
            user_id = uuid.uuid4()
            conn.execute(
                "INSERT INTO users (user_id, username, password_hash, role, org_id, investor_id,"
                " totp_secret_enc) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    user_id,
                    u["username"],
                    hash_password(password),
                    u["role"],
                    u["org_id"],
                    u["investor_id"],
                    cipher.encrypt(totp_secret, aad("users", "totp_secret", str(user_id))),
                ),
            )
            created += 1
        for investor_id, units in data["demo_holdings"].items():
            conn.execute(
                "INSERT INTO register_holdings (investor_id, units) VALUES (%s,%s)"
                " ON CONFLICT (investor_id) DO NOTHING",
                (investor_id, units),
            )
    return created


def main() -> None:
    from app.config import get_settings
    from app.tools.init_secrets import demo_credentials

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", action="store_true", help="load the fictional reference data")
    parser.add_argument("--app-role", action="store_true", help="create or update the API database role")
    parser.add_argument("--demo-users", action="store_true", help="create the fictional portal accounts")
    args = parser.parse_args()
    settings = get_settings()
    url = settings.database_url.get_secret_value()
    if not url:
        raise SystemExit("No database configured (set LAB_DB_* or LAB_DATABASE_URL)")
    key = settings.data_key.get_secret_value()
    cipher = FieldCipher({1: parse_key(key)}, 1) if key else None
    if cipher is None and (args.seed or args.demo_users):
        raise SystemExit("LAB_DATA_KEY is required: personal data is only ever stored encrypted")
    with psycopg.connect(url) as conn:
        print("applied:", apply_migrations(conn, cipher) or "nothing pending")
        if args.seed:
            print("rows:", seed(conn, cipher))
        if args.app_role:
            password_file = Path(os.environ["LAB_APP_DB_PASSWORD_FILE"])
            provision_app_role(conn, password_file.read_text(encoding="utf-8").strip())
            print("application role ready:", APP_ROLE)
        if args.demo_users:
            print("demo users created:", seed_demo_users(conn, cipher, demo_credentials()))


if __name__ == "__main__":
    main()

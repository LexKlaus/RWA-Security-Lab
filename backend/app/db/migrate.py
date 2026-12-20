"""Minimal, ordered SQL migrations and the fictional seed (Phase 2).

Usage (stack running, from the backend directory or inside the container):

    python -m app.db.migrate            # apply pending migrations
    python -m app.db.migrate --seed     # ... and load the fictional assets, custody book and investors

The database URL comes from the same validated settings as the API, so the CTL-33 local-only guard applies.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import psycopg

from app.services.identity import identity_ref, new_salt
from app.services.reference import bonds_data, investors_data

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql"))


def apply_migrations(conn: psycopg.Connection) -> list[str]:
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
            conn.execute(f.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
        applied.append(f.name)
    return applied


def seed(conn: psycopg.Connection) -> dict[str, int]:
    """Insert fictional reference data. Idempotent: existing rows are left alone."""
    bonds, people = bonds_data(), investors_data()
    with conn.transaction():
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
            salt = new_salt()
            conn.execute(
                "INSERT INTO investors (investor_id, legal_name, date_of_birth, country_code, investor_type,"
                " identity_salt, identity_ref) VALUES (%s,%s,%s,%s,%s,%s,%s)"
                " ON CONFLICT (investor_id) DO NOTHING",
                (
                    inv["investor_id"],
                    inv["legal_name"],
                    inv["date_of_birth"],
                    inv["country_code"],
                    inv["investor_type"],
                    salt,
                    identity_ref(inv["investor_id"], salt),
                ),
            )
    return {
        t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]  # noqa: S608 - fixed table names
        for t in ("assets", "custody_book", "investors")
    }


def main() -> None:
    from app.config import get_settings

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", action="store_true", help="load the fictional reference data")
    args = parser.parse_args()
    url = get_settings().database_url.get_secret_value()
    if not url:
        raise SystemExit("No database configured (set LAB_DB_* or LAB_DATABASE_URL)")
    with psycopg.connect(url) as conn:
        print("applied:", apply_migrations(conn) or "nothing pending")
        if args.seed:
            print("rows:", seed(conn))


if __name__ == "__main__":
    main()

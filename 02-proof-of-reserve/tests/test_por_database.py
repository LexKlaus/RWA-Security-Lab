"""Phase 2 database schema against a real PostgreSQL (POR-DB-01..05).

Needs ``LAB_TEST_DATABASE_URL`` pointing at a disposable local database (CI provides a PostgreSQL service; locally
``docker compose up postgres``). Without it these tests are skipped and reported as skipped, never as passed.
"""

from __future__ import annotations

import os
import uuid

import pytest

psycopg = pytest.importorskip("psycopg")

from app.config import _check_local_db_url  # noqa: E402
from app.crypto.fieldenc import FieldCipher  # noqa: E402
from app.db.migrate import apply_migrations, migration_files, seed  # noqa: E402

URL = os.environ.get("LAB_TEST_DATABASE_URL", "")
CIPHER = FieldCipher({1: b"k" * 32}, 1)  # throwaway key: the seed stores personal data encrypted (Phase 5)
pytestmark = pytest.mark.skipif(not URL, reason="LAB_TEST_DATABASE_URL not set (no local PostgreSQL)")


@pytest.fixture
def conn():
    _check_local_db_url(URL)  # the CTL-33 guard applies to the test database too
    schema = f"t_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(URL, autocommit=False) as c:
        c.execute(f"CREATE SCHEMA {schema}")
        c.execute(f"SET search_path TO {schema}")
        c.commit()
        yield c
        c.rollback()
        c.execute(f"DROP SCHEMA {schema} CASCADE")
        c.commit()


def test_POR_DB_01_migrations_apply_once(conn):
    applied = apply_migrations(conn)
    assert applied == [f.name for f in migration_files()]
    assert applied[0] == "0001_phase2_reserves_identity.sql"
    assert apply_migrations(conn) == []


def test_POR_DB_02_seed_is_fictional_and_idempotent(conn):
    apply_migrations(conn)
    first = seed(conn, CIPHER)
    assert first == {"assets": 6, "custody_book": 5, "investors": 4}
    assert seed(conn, CIPHER) == first
    codes = [r[0] for r in conn.execute("SELECT code FROM assets")]
    assert all(c.startswith("SIM-") for c in codes)


def test_POR_DB_03_duplicate_statement_lines_are_kept_for_detection(conn):
    apply_migrations(conn)
    conn.execute("INSERT INTO custodian_statements (statement_id, custodian_code, as_of) VALUES ('S1','C',now())")
    for line in (1, 2):
        conn.execute(
            "INSERT INTO custodian_positions VALUES ('S1', %s, 'POS-0001', 'SIM-GB-2031', 'ACC-1', 10, 100)", (line,)
        )
    assert conn.execute("SELECT count(*) FROM custodian_positions WHERE position_code='POS-0001'").fetchone() == (2,)


def test_POR_DB_04_register_event_cannot_be_applied_twice(conn):
    apply_migrations(conn)
    sql = "INSERT INTO register_events (block_number, log_index, from_wallet, to_wallet, value) VALUES (1,0,'a','b',5)"
    conn.execute(sql)
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(sql)


def test_POR_DB_05_constraints_refuse_bad_data(conn):
    apply_migrations(conn)
    seed(conn, CIPHER)
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO register_holdings VALUES ('INV-0001', -1)")  # negative holding
    conn.rollback()
    conn.execute(f"SET search_path TO {conn.execute('SELECT current_schemas(false)').fetchone()[0][0]}")

"""KYC data protection (API-PII-xx; CTL-26, TM-034, TM-046, TM-047)."""

from __future__ import annotations

import base64
import logging
import secrets

import psycopg
import pytest
from api_lab import API, URL, _admin, lab, template
from app.api.core import ApiError
from app.crypto.fieldenc import FieldCipher, FieldDecryptionError, aad, parse_key
from app.db import migrate

DOC = "XF-0012345"
SECRETS = ("Ada Fictional", "1980-01-01", DOC)


def _case(lab, client) -> str:
    r = client.post(f"{API}/kyc-cases", json={"document_type": "passport", "document_number": DOC})
    assert r.status_code == 201, r.text
    return r.json()["case_id"]


def test_API_PII_01_encryption_round_trip_uses_fresh_nonces():
    c = FieldCipher({1: b"k" * 32}, 1)
    a, b = c.encrypt("same", "ctx"), c.encrypt("same", "ctx")
    assert a != b
    assert c.decrypt_text(a, "ctx") == c.decrypt_text(b, "ctx") == "same"


def test_API_PII_02_altered_or_moved_ciphertext_does_not_decrypt():
    c = FieldCipher({1: b"k" * 32}, 1)
    blob = c.encrypt("1980-01-01", aad("investors", "date_of_birth", "INV-0001"))
    for bad_blob, context in (
        (blob[:-1] + bytes([blob[-1] ^ 1]), aad("investors", "date_of_birth", "INV-0001")),
        (blob, aad("investors", "date_of_birth", "INV-0002")),  # copied to another investor
        (blob, aad("investors", "legal_name", "INV-0001")),  # copied to another column
        (bytes([1, 9]) + blob[2:], aad("investors", "date_of_birth", "INV-0001")),  # unknown key id
        (b"", "x"),
    ):
        with pytest.raises(FieldDecryptionError):
            c.decrypt(bad_blob, context)


def test_API_PII_03_key_rotation_keeps_old_values_readable():
    old = FieldCipher({1: b"a" * 32}, 1).encrypt("v", "x")
    both = FieldCipher({1: b"a" * 32, 2: b"b" * 32}, 2)
    assert both.decrypt_text(old, "x") == "v"
    assert both.encrypt("v", "x")[1] == 2


@pytest.mark.parametrize("bad", ["not base64!", base64.b64encode(b"short").decode()])
def test_API_PII_04_bad_keys_are_refused(bad):
    with pytest.raises(ValueError):
        parse_key(bad)


def test_API_PII_05_no_personal_data_in_any_table(lab):
    """Dump every table as the database owner: names, birth dates and document numbers must not appear."""
    _case(lab, lab.login("ada.investor"))
    with lab.owner() as conn:
        tables = [r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")]
        dump = "\n".join(str(conn.execute(f"SELECT t::text FROM {t} t").fetchall()) for t in tables)
        columns = {r[0] for r in conn.execute("SELECT column_name FROM information_schema.columns")}
    assert len(tables) > 10 and "INV-0001" in dump  # the dump really contains the rows
    for value in SECRETS:
        assert value not in dump
        assert value.encode().hex() not in dump
    assert not {"legal_name", "date_of_birth", "identity_salt"} & columns


def test_API_PII_06_each_role_sees_only_what_it_needs(lab):
    url = f"{API}/investors/INV-0001"
    names = {
        u: lab.login(u, mfa=False).get(url).json()["legal_name"]
        for u in ("ada.investor", "alpha.admin", "compliance.one", "issuer.one")
    }
    assert names == {
        "ada.investor": "Ada Fictional",
        "alpha.admin": "Ada Fictional",
        "compliance.one": "A*** F***",
        "issuer.one": None,
    }


def test_API_PII_07_responses_have_exactly_the_documented_fields(lab):
    ada = lab.login("ada.investor")
    case = ada.get(f"{API}/kyc-cases/{_case(lab, ada)}").json()
    assert set(case) == {
        "case_id",
        "investor_id",
        "document_type",
        "document_number_masked",
        "status",
        "submitted_at",
    }
    assert case["document_number_masked"] == "******45"
    investor = ada.get(f"{API}/investors/INV-0001").json()
    assert set(investor) == {"investor_id", "org_id", "legal_name", "country_code", "investor_type"}
    session = ada.get(f"{API}/auth/session").text
    assert "hash" not in session and "totp" not in session


def test_API_PII_08_reveal_needs_a_reason_is_audited_and_limited(lab):
    case = _case(lab, lab.login("ada.investor"))
    officer = lab.login("compliance.one")
    url = f"{API}/admin/kyc-cases/{case}/reveal"
    assert officer.post(url, json={}).status_code == 422
    r = officer.post(url, json={"reason": "Name check for case review"})
    assert r.json() == {
        "case_id": case,
        "legal_name": "Ada Fictional",
        "date_of_birth": "1980-01-01",
        "document_number": DOC,
    }
    rows = lab.audit_rows("kyc.reveal")
    assert [(r[0], r[1], r[2], r[3]["reason"]) for r in rows] == [
        ("compliance.one", case, "success", "Name check for case review")
    ]
    codes = [officer.post(url, json={"reason": "bulk export attempt"}).status_code for _ in range(12)]
    assert codes.count(200) == 9 and set(codes[-3:]) == {429}


def test_API_PII_09_validation_errors_do_not_repeat_the_input(lab):
    r = lab.client().post(f"{API}/auth/login", json={"username": "ADA!", "password": "hunter2-secret", "x": 1})
    assert r.status_code == 422
    assert "hunter2" not in r.text and "ADA!" not in r.text
    ada = lab.login("ada.investor")
    r = ada.post(f"{API}/kyc-cases", json={"document_type": "passport", "document_number": "bad number é 12345"})
    assert r.status_code == 422 and "12345" not in r.text
    assert r.json()["fields"] == ["body.document_number"]


def test_API_PII_10_logs_contain_no_personal_data_or_secrets(lab, caplog):
    caplog.set_level(logging.DEBUG)
    ada = lab.login("ada.investor")
    case = _case(lab, ada)
    ada.post(f"{API}/kyc-cases", json={"document_type": "passport", "document_number": DOC})
    lab.login("compliance.one").post(f"{API}/admin/kyc-cases/{case}/reveal", json={"reason": "log check"})
    text = caplog.text
    assert "refused code=case_open" in text  # the API logger was captured
    password, totp = lab.template.credentials["ada.investor"]
    for value in (*SECRETS, password, totp.hex(), lab.webhook_secret, ada.headers["x-csrf-token"]):
        assert value not in text


def test_API_PII_11_unexpected_errors_are_generic_in_response_and_log(lab, caplog, monkeypatch):
    ada = lab.login("ada.investor")

    def boom(*_args, **_kwargs):
        raise RuntimeError(f"failed for {DOC}")

    monkeypatch.setattr(lab.platform.cipher, "encrypt", boom)
    r = ada.post(f"{API}/kyc-cases", json={"document_type": "passport", "document_number": DOC})
    assert (r.status_code, r.json()["error"]) == (500, "internal")
    assert DOC not in r.text and DOC not in caplog.text
    assert "unexpected error type=RuntimeError" in caplog.text


def test_API_PII_12_audit_log_has_no_personal_data(lab):
    ada = lab.login("ada.investor")
    _case(lab, ada)
    lab.login("compliance.one").post(
        f"{API}/admin/investors",
        json={
            "investor_id": "INV-0100",
            "org_id": "ORG-FIRM-A",
            "legal_name": "Eve Invented",
            "date_of_birth": "1970-02-03",
            "country_code": 901,
            "investor_type": "professional",
        },
    )
    with lab.owner() as conn:
        log = str(conn.execute("SELECT * FROM audit_log").fetchall())
    assert "INV-0100" in log
    for value in (*SECRETS, "Eve Invented", "1970-02-03"):
        assert value not in log


def test_API_PII_13_rows_from_before_phase_5_are_encrypted_by_the_migration(template, monkeypatch):
    """Upgrade path of an existing lab database: plaintext rows from Phase 2 end up encrypted, none is lost."""
    db = f"api_mig_{secrets.token_hex(5)}"
    key = secrets.token_bytes(32)
    files = migrate.migration_files()
    with _admin() as admin:
        admin.execute(f"CREATE DATABASE {db}")
        try:
            with psycopg.connect(URL, dbname=db) as conn:
                monkeypatch.setattr(migrate, "migration_files", lambda: files[:1])
                migrate.apply_migrations(conn)
                conn.execute(
                    "INSERT INTO investors VALUES ('INV-0001','Ada Fictional','1980-01-01',901,'professional',"
                    " %s, %s), ('INV-0777','Old Record','1999-09-09',901,'retail', %s, %s)",
                    (b"s" * 32, b"r" * 32, b"t" * 32, b"q" * 32),
                )
                conn.commit()
                monkeypatch.setattr(migrate, "migration_files", lambda: files)
                with pytest.raises(RuntimeError, match="LAB_DATA_KEY"):
                    migrate.apply_migrations(conn)  # refuses instead of dropping data
                assert conn.execute("SELECT legal_name FROM investors ORDER BY 1").fetchall() == [
                    ("Ada Fictional",),
                    ("Old Record",),
                ]
                cipher = FieldCipher({1: key}, 1)
                assert migrate.apply_migrations(conn, cipher) == ["0003_phase5_encrypt_pii_and_rls.sql"]
                rows = conn.execute(
                    "SELECT investor_id, org_id, legal_name_enc, identity_salt_enc FROM investors ORDER BY 1"
                ).fetchall()
            assert [(r[0], r[1]) for r in rows] == [("INV-0001", "ORG-FIRM-A"), ("INV-0777", "ORG-UNASSIGNED")]
            assert cipher.decrypt_text(rows[0][2], aad("investors", "legal_name", "INV-0001")) == "Ada Fictional"
            assert cipher.decrypt(rows[1][3], aad("investors", "identity_salt", "INV-0777")) == b"t" * 32
        finally:
            admin.execute(f"DROP DATABASE {db} WITH (FORCE)")


def test_API_PII_14_ciphertext_swapped_in_the_database_is_detected(lab):
    """Someone with write access to the database copies one investor's name onto another record."""
    with lab.owner() as conn:
        conn.execute(
            "UPDATE investors SET legal_name_enc = (SELECT legal_name_enc FROM investors"
            " WHERE investor_id='INV-0002') WHERE investor_id='INV-0001'"
        )
    r = lab.login("ada.investor", mfa=False).get(f"{API}/investors/INV-0001")
    assert r.status_code == 500 and "Placeholder" not in r.text


def test_API_PII_15_api_errors_carry_no_free_text_detail():
    assert ApiError(404, "not_found", "No such record.").detail == {}

"""Audit trail of the API (API-AUD-xx; CTL-28 and CTL-40, both partial until Module 10)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from api_lab import API, lab, template
from app.api.core import ANONYMOUS


def _verify(lab) -> dict:
    return lab.login("auditor.one", mfa=False).get(f"{API}/admin/audit/verify").json()


def _activity(lab) -> None:
    ada = lab.login("ada.investor")
    for units in ("1", "2", "3"):
        ada.post(f"{API}/redemptions", json={"units": units})


def test_API_AUD_01_successful_and_refused_operations_are_recorded(lab):
    ada = lab.login("ada.investor")
    rid = ada.post(f"{API}/redemptions", json={"units": "7"}).json()["request_id"]
    ada.get(f"{API}/admin/audit")
    rows = lab.login("auditor.one", mfa=False).get(f"{API}/admin/audit").json()
    seen = {(r["actor"], r["action"], r["target"], r["outcome"]) for r in rows}
    assert ("ada.investor", "auth.login", "ada.investor", "success") in seen
    assert ("ada.investor", "redemption.request", rid, "success") in seen
    assert any(a == "access.denied" and o == "denied" and who == "ada.investor" for who, a, _, o in seen)
    assert all(len(r["request_id"]) == 32 and r["at"] for r in rows)


def test_API_AUD_02_entry_and_change_are_stored_together_or_not_at_all(lab, monkeypatch):
    from app.api import routes_investor

    ada = lab.login("ada.investor")

    def fail(*_a, **_k):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr(routes_investor, "audit", fail)
    assert ada.post(f"{API}/redemptions", json={"units": "7"}).status_code == 500
    assert ada.get(f"{API}/redemptions").json() == []


def test_API_AUD_03_intact_chain_verifies(lab):
    _activity(lab)
    result = _verify(lab)
    assert result["intact"] is True and result["entries"] >= 6


def test_API_AUD_04_changed_entry_is_detected(lab):
    _activity(lab)
    with lab.owner() as conn:
        conn.execute("UPDATE audit_log SET actor = 'ben.investor' WHERE id = 4")
    assert _verify(lab) | {"entries": 0} == {"intact": False, "entries": 0, "first_broken_id": 4}


def test_API_AUD_05_deleted_entry_is_detected(lab):
    _activity(lab)
    with lab.owner() as conn:
        conn.execute("DELETE FROM audit_log WHERE id = 3")
    assert _verify(lab)["first_broken_id"] == 4


def test_API_AUD_06_known_limit_removed_tail_is_not_detected(lab):
    """Documents the gap that external anchoring (CTL-40, Module 10) has to close."""
    _activity(lab)
    with lab.owner() as conn:
        conn.execute("DELETE FROM audit_log WHERE id >= 4")
    assert _verify(lab)["intact"] is True


def test_API_AUD_07_parallel_writers_do_not_fork_the_chain(lab):
    def attempt(i):
        lab.client().post(f"{API}/auth/login", json={"username": f"user{i}", "password": "x"})

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(attempt, range(20)))
    result = _verify(lab)
    assert result["intact"] is True and result["entries"] == 21


def test_API_AUD_08_api_cannot_choose_id_or_hash(lab):
    with lab.platform.tx(ANONYMOUS) as conn:
        conn.execute(
            "INSERT INTO audit_log VALUES"
            " (999, now(), 'x', 'x', NULL, 'a', 't', 'success', 'r', '{}', '\\x00', '\\x00')"
        )
    with lab.owner() as conn:
        row = conn.execute("SELECT id, length(hash) FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    assert row == (1, 32)

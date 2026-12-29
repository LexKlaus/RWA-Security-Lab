"""Object-level, function-level and tenant authorisation (API-AUTHZ-xx; CTL-22, TM-034, TM-035)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest
import yaml
from api_lab import API, lab, template
from app.api import routes_admin, routes_auth, routes_investor, routes_webhook
from app.api.core import Access, Principal, Public
from app.api.routes_webhook import WebhookCaller
from fastapi.routing import APIRoute

MATRIX = yaml.safe_load((Path(__file__).resolve().parents[1] / "access-matrix.yaml").read_text(encoding="utf-8"))
ROLES = MATRIX["roles"]
USER_OF = {
    "investor": "ada.investor",
    "firm_admin": "alpha.admin",
    "issuer_operator": "issuer.one",
    "compliance_officer": "compliance.one",
    "custodian_operator": "custodian.one",
    "auditor": "auditor.one",
}
SAMPLE_IDS = {
    "investor_id": "INV-0001",
    "case_id": "KYC-0000000000000000",
    "request_id": "RED-0000000000000000",
    "change_id": "CHG-0000000000000000",
    "code": "SIM-GB-2029",
}


def routes() -> dict[tuple[str, str], object]:
    """(method, path) -> the access dependency declared on the route, or None if there is none."""
    out = {}
    for module in (routes_auth, routes_investor, routes_admin, routes_webhook):
        for r in module.router.routes:
            assert isinstance(r, APIRoute)
            guards = [
                d.call
                for d in r.dependant.dependencies
                if isinstance(d.call, Access) or d.call in (Public, WebhookCaller)
            ]
            assert len(guards) <= 1, f"{r.path} declares more than one access rule"
            for method in r.methods:
                out[(method, r.path)] = guards[0] if guards else None
    return out


def test_API_AUTHZ_01_every_route_declares_access_and_matches_the_matrix(lab):
    declared = {}
    for key, guard in routes().items():
        assert guard is not None, f"{key} has no access rule"
        if guard is Public:
            declared[key] = ("public", False)
        elif guard is WebhookCaller:
            declared[key] = ("webhook", False)
        else:
            declared[key] = ("any" if guard.roles == set(ROLES) else sorted(guard.roles), guard.mfa)
    matrix = {
        (e["method"], e["path"]): (e["roles"] if isinstance(e["roles"], str) else sorted(e["roles"]), e["mfa"])
        for e in MATRIX["endpoints"]
    }
    assert declared == matrix
    # Nothing is reachable under /api that is not in these routers.
    published = {(m.upper(), p.removeprefix(API)) for p, ops in lab.app.openapi()["paths"].items() for m in ops}
    assert published == set(matrix)


def test_API_AUTHZ_02_every_endpoint_called_as_every_role(lab):
    clients = {role: lab.login(user) for role, user in USER_OF.items()}
    anonymous, calls = lab.client(), 0
    for e in MATRIX["endpoints"]:
        if e["roles"] in ("public", "webhook") or e["path"].startswith("/auth/logout"):
            continue
        url = API + e["path"].format(**SAMPLE_IDS)
        assert anonymous.request(e["method"], url, json={}).status_code == 401, url
        for role, client in clients.items():
            body = {} if e["method"] == "POST" else None
            r = client.request(e["method"], url, json=body)
            calls += 1
            allowed = e["roles"] == "any" or role in e["roles"]
            if allowed:
                assert r.status_code not in (401, 403), (role, url, r.text)
            else:
                assert (r.status_code, r.json()["error"]) == (403, "forbidden"), (role, url, r.text)
        lab.clock.advance(5)
    assert calls == 25 * len(ROLES)


def test_API_AUTHZ_03_sensitive_functions_need_a_recent_code(lab):
    clients = {role: lab.login(user, mfa=False) for role, user in USER_OF.items()}
    checked = 0
    for e in MATRIX["endpoints"]:
        if not e["mfa"]:
            continue
        r = clients[e["roles"][0]].request(e["method"], API + e["path"].format(**SAMPLE_IDS), json={})
        assert (r.status_code, r.json()["error"]) == (403, "mfa_required"), e
        checked += 1
    assert checked == 11


def test_API_AUTHZ_04_investor_cannot_read_another_investor(lab):
    """Same firm (INV-0004) and other firm (INV-0002): both look like a record that does not exist."""
    ada = lab.login("ada.investor")
    assert ada.get(f"{API}/investors/INV-0001").json()["legal_name"] == "Ada Fictional"
    missing = ada.get(f"{API}/investors/INV-9999")
    for other in ("INV-0004", "INV-0002"):
        for path in (f"/investors/{other}", f"/investors/{other}/holding"):
            r = ada.get(API + path)
            assert (r.status_code, r.text) == (404, missing.text)
    assert [i["investor_id"] for i in ada.get(f"{API}/investors").json()] == ["INV-0001"]
    assert ("ada.investor", "INV-0002", "denied") in [r[:3] for r in lab.audit_rows("investor.read")]


def test_API_AUTHZ_05_firm_administrator_sees_only_the_own_firm(lab):
    alpha, beta = lab.login("alpha.admin"), lab.login("beta.admin")
    assert [i["investor_id"] for i in alpha.get(f"{API}/investors").json()] == ["INV-0001", "INV-0004"]
    assert [i["investor_id"] for i in beta.get(f"{API}/investors").json()] == ["INV-0002", "INV-0003"]
    assert beta.get(f"{API}/investors/INV-0001").status_code == 404
    assert beta.get(f"{API}/investors/INV-0001/holding").status_code == 404


def test_API_AUTHZ_06_redemptions_are_isolated_between_accounts_and_firms(lab):
    ada, ben = lab.login("ada.investor"), lab.login("ben.investor")
    rid = ada.post(f"{API}/redemptions", json={"units": "1000000"}).json()["request_id"]
    url = f"{API}/redemptions/{rid}"
    assert ada.get(url).status_code == 200
    assert ben.get(url).status_code == 404
    assert ben.get(f"{API}/redemptions").json() == []
    assert ben.post(f"{url}/cancel").status_code == 404
    assert lab.login("alpha.admin").get(url).status_code == 200
    assert lab.login("beta.admin").get(url).status_code == 404
    assert lab.login("beta.admin", mfa=False).get(f"{API}/redemptions").json() == []
    assert ada.get(url).json()["status"] == "pending"  # the refused attempts changed nothing


def test_API_AUTHZ_07_kyc_cases_are_need_to_know(lab):
    ada, ben = lab.login("ada.investor"), lab.login("ben.investor")
    doc = {"document_type": "passport", "document_number": "XF-0012345"}
    case = ada.post(f"{API}/kyc-cases", json=doc).json()["case_id"]
    assert ada.get(f"{API}/kyc-cases/{case}").status_code == 200
    assert ben.get(f"{API}/kyc-cases/{case}").status_code == 404
    assert ben.get(f"{API}/kyc-cases").json() == []
    assert lab.login("alpha.admin").get(f"{API}/kyc-cases/{case}").status_code == 403


def test_API_AUTHZ_08_request_body_cannot_name_another_investor(lab):
    ada = lab.login("ada.investor")
    for extra in ({"investor_id": "INV-0002"}, {"status": "approved"}, {"requested_by": "x"}):
        r = ada.post(f"{API}/redemptions", json={"units": "1", **extra})
        assert (r.status_code, r.json()["error"]) == (422, "invalid_input")


@pytest.mark.parametrize("username", ["ada.investor", "alpha.admin", "custodian.one", "auditor.one", "compliance.one"])
def test_API_AUTHZ_09_asset_records_cannot_be_changed_by_others(lab, username):
    body = {"eligible": True, "haircut_bps": 0, "reason": "no haircut please"}
    r = lab.login(username).post(f"{API}/admin/assets/SIM-GB-2029/changes", json=body)
    assert (r.status_code, r.json()["error"]) == (403, "forbidden")
    with lab.owner() as conn:
        assert conn.execute("SELECT count(*) FROM asset_changes").fetchone() == (0,)
        assert conn.execute("SELECT haircut_bps FROM assets WHERE code='SIM-GB-2029'").fetchone() == (200,)
    assert (username, "POST /admin/assets/{code}/changes", "denied") in [
        (a, t.replace(API, ""), o) for a, t, o, _ in lab.audit_rows("access.denied")
    ]


def test_API_AUTHZ_10_asset_change_needs_a_second_person(lab):
    one, two = lab.login("issuer.one"), lab.login("issuer.two")
    body = {"eligible": True, "haircut_bps": 350, "reason": "Quarterly haircut review"}
    change = one.post(f"{API}/admin/assets/SIM-GB-2029/changes", json=body).json()["change_id"]
    url = f"{API}/admin/asset-changes/{change}/decision"
    r = one.post(url, json={"decision": "approve"})
    assert (r.status_code, r.json()["error"]) == (403, "self_approval")
    haircut = {a["code"]: a["haircut_bps"] for a in one.get(f"{API}/admin/assets").json()}
    assert haircut["SIM-GB-2029"] == 200  # a proposal alone changes nothing
    assert two.post(url, json={"decision": "approve"}).json()["status"] == "approved"
    haircut = {a["code"]: a["haircut_bps"] for a in one.get(f"{API}/admin/assets").json()}
    assert haircut["SIM-GB-2029"] == 350
    assert two.post(url, json={"decision": "approve"}).status_code == 409


def test_API_AUTHZ_11_redemption_is_decided_once_and_not_by_the_investor(lab):
    ada, issuer = lab.login("ada.investor"), lab.login("issuer.one")
    rid = ada.post(f"{API}/redemptions", json={"units": "5"}).json()["request_id"]
    url = f"{API}/admin/redemptions/{rid}/decision"
    assert ada.post(url, json={"decision": "approve"}).status_code == 403
    assert issuer.post(url, json={"decision": "approve"}).json()["status"] == "approved"
    assert issuer.post(url, json={"decision": "reject"}).status_code == 404
    assert ada.post(f"{API}/redemptions/{rid}/cancel").status_code == 404


def test_API_AUTHZ_12_parallel_requests_cannot_overdraw_the_holding(lab):
    ada = lab.login("ada.investor")  # holds 250,000,000,000 units
    headers, cookies = dict(ada.headers), dict(ada.cookies)

    def ask(_):
        c = lab.client()
        c.cookies.update(cookies)
        return c.post(f"{API}/redemptions", json={"units": "100000000000"}, headers=headers).status_code

    with ThreadPoolExecutor(8) as pool:
        codes = sorted(pool.map(ask, range(8)))
    assert codes == [201, 201] + [409] * 6
    assert ada.get(f"{API}/investors/INV-0001/holding").json()["available_units"] == "50000000000"


# ---------------------------------------------------------------- the database enforces the same rules

ADA = Principal(None, "x", "investor", "ORG-FIRM-A", "INV-0001")


def test_API_RLS_01_without_context_no_tenant_rows_are_visible(lab):
    with lab.platform.pool.connection() as conn:
        for table in ("investors", "register_holdings", "kyc_cases", "redemption_requests", "audit_log"):
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,), table
    with lab.owner() as conn:
        assert conn.execute("SELECT count(*) FROM investors").fetchone() == (4,)


def test_API_RLS_02_query_without_a_filter_still_returns_only_own_rows(lab):
    """The point of the second layer: a handler that forgets its WHERE clause leaks nothing."""
    with lab.platform.tx(ADA) as conn:
        assert conn.execute("SELECT investor_id FROM investors").fetchall() == [("INV-0001",)]
        assert conn.execute("SELECT investor_id FROM register_holdings").fetchall() == [("INV-0001",)]


def test_API_RLS_03_context_does_not_survive_the_transaction(lab):
    with lab.platform.tx(ADA) as conn:
        pid = conn.info.backend_pid
    with lab.platform.pool.connection() as conn:
        assert conn.info.backend_pid == pid  # same pooled connection, no leftover identity
        assert conn.execute("SELECT count(*) FROM investors").fetchone() == (0,)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_log SET actor = 'x'",
        "DELETE FROM audit_log",
        "DELETE FROM redemption_requests",
        "UPDATE users SET role = 'auditor'",
        "UPDATE users SET password_hash = 'x'",
        "UPDATE investors SET org_id = 'ORG-FIRM-B'",
        "UPDATE register_holdings SET units = 1",
        "UPDATE assets SET reference_price_pct_e4 = 1",
        "INSERT INTO users SELECT * FROM users",
        "CREATE TABLE t (x int)",
        "ALTER TABLE investors DISABLE ROW LEVEL SECURITY",
        "SELECT * FROM schema_migrations",
    ],
)
def test_API_RLS_04_api_role_lacks_the_privilege(lab, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), lab.platform.tx(ADA) as conn:
        conn.execute(statement)


def test_API_RLS_05_api_role_is_not_privileged(lab):
    with lab.owner() as conn:
        row = conn.execute(
            "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = %s",
            (lab.template.role,),
        ).fetchone()
    assert row == (False, False, False, False)


def test_API_RLS_06_investor_context_cannot_write_for_someone_else(lab):
    with lab.owner() as conn:
        uid = conn.execute("SELECT user_id FROM users WHERE username='ada.investor'").fetchone()[0]
    sql = (
        "INSERT INTO redemption_requests (request_id, investor_id, units, status, requested_by, requested_at)"
        " VALUES ('RED-00000000000000aa', %s, 1, %s, %s, now())"
    )
    for investor, status in (("INV-0002", "pending"), ("INV-0001", "approved")):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), lab.platform.tx(ADA) as conn:
            conn.execute(sql, (investor, status, uid))

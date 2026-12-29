#!/usr/bin/env python3
"""Control-effectiveness check for the API (API-MUT-01..24): switch off one control at a time and confirm that
the Module 09 tests FAIL. A mutant that "survives" means that no test protects that control.

Each mutant is applied to its own temporary copy, never to the working tree, so mutants can run in parallel. A
mutant's run stops at the first failing test.
Needs LAB_TEST_DATABASE_URL (a disposable local PostgreSQL) and the backend environment:
    cd backend && LAB_TEST_DATABASE_URL=... uv run python ../infrastructure/scripts/api-mutation-check.py [ID ...]
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE, AUTH, ROUTES = "app/api/core.py", "app/services/auth.py", "app/api/routes_auth.py"
INVESTOR, ADMIN, HOOK = "app/api/routes_investor.py", "app/api/routes_admin.py", "app/api/routes_webhook.py"
SETUP, RLS = "app/api/setup.py", "app/db/migrations/0003_phase5_encrypt_pii_and_rls.sql"

# id, file, original text (must occur exactly once), replacement, what is switched off
MUTANTS = [
    ("01", CORE, "if principal.role not in self.roles:", "if False:", "CTL-22 role check"),
    ("02", CORE, "if self.mfa and not (", "if False and not (", "CTL-21 one-time code for sensitive actions"),
    ("03", CORE, "or now - seen >= IDLE_TIMEOUT", "", "CTL-21 idle timeout"),
    ("04", CORE, "or now >= expires", "", "CTL-21 absolute session lifetime"),
    ("05", CORE, "if disabled or revoked", "if disabled", "CTL-21 sign-out ends the session on the server"),
    ("06", CORE, "if disabled or revoked", "if revoked", "CTL-21 disabled accounts lose access"),
    ("07", CORE, "if token_hash(supplied) != token_hash(expected):", "if False:", "CTL-21 CSRF token"),
    ("08", CORE, "if origin is not None and origin not in", "if False and origin not in", "CTL-21 Origin check"),
    ("09", CORE, "        if wait:\n", "        if False:\n", "CTL-24 rate limits"),
    ("10", AUTH, " and step > last_step:", ":", "CTL-21 one-time codes work once"),
    (
        "11",
        ROUTES,
        "blocked = bool(row) and (row[5] or",
        "blocked = bool(row) and (False or",
        "CTL-21 disabled accounts cannot sign in",
    ),
    ("12", ROUTES, "row[6] is not None and platform.now() < row[6]", "False", "CTL-24 account lock"),
    ("13", AUTH, "if abs(now - ts) > WEBHOOK_WINDOW:", "if False:", "CTL-25 webhook time window"),
    (
        "14",
        AUTH,
        "if not any([hmac.compare_digest(sign_webhook(s, ts, body).encode(), supplied) for s in secrets_]):",
        "if False:",
        "CTL-25 webhook signature",
    ),
    (
        "15",
        RLS,
        "OR (app_ctx('role') = 'firm_admin' AND org_id = app_ctx('org_id'))",
        "OR (app_ctx('role') = 'firm_admin')",
        "CTL-23 isolation between organisations",
    ),
    (
        "16",
        RLS,
        "OR (app_ctx('role') = 'investor' AND investor_id = app_ctx('investor_id')));\nCREATE POLICY investors_i",
        "OR (app_ctx('role') = 'investor'));\nCREATE POLICY investors_i",
        "CTL-22 isolation between investors",
    ),
    ("17", RLS, "ALTER TABLE kyc_cases            ENABLE ROW LEVEL SECURITY;", "", "CTL-22 row security on KYC cases"),
    ("18", ADMIN, "if found[0] == user.user_id:", "if False:", "CTL-22 second person for asset changes"),
    (
        "19",
        ADMIN,
        '"approve": {"provider_passed"},',
        '"approve": {"submitted", "provider_passed"},',
        "CTL-25 KYC approval needs the provider result",
    ),
    (
        "20",
        ADMIN,
        'audit(conn, platform, user, request, "kyc.reveal", case_id, reason=body.reason)',
        "pass",
        "CTL-27 audit entry for access to personal data",
    ),
    ("21", INVESTOR, "name = mask(name)", "pass", "CTL-26 masking of names"),
    ("22", INVESTOR, "if signer != wallet:", "if False:", "CTL-22 proof of wallet control"),
    (
        "23",
        INVESTOR,
        "if units > held - reserved:",
        "if units > held:",
        "CTL-22 reserved units cannot be redeemed twice",
    ),
    (
        "24",
        SETUP,
        "app.add_exception_handler(RequestValidationError, on_validation_error)",
        "pass",
        "CTL-26 rejected input is not echoed",
    ),
]


def run(mutant: tuple) -> tuple[bool, str]:
    number, file, old, new, what = mutant
    name = f"API-MUT-{number}"
    with tempfile.TemporaryDirectory(prefix="rwa-api-mut-") as tmp:
        for part in ("backend/app", "09-web-api-security"):
            shutil.copytree(ROOT / part, Path(tmp) / part, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "backend/pyproject.toml", Path(tmp) / "backend")
        target = Path(tmp) / "backend" / file
        source = target.read_text(encoding="utf-8")
        if source.count(old) != 1:
            return False, f"ERROR    {name}  anchor found {source.count(old)} times in {file}"
        target.write_text(source.replace(old, new), encoding="utf-8")
        result = subprocess.run(  # noqa: S603 - fixed command
            [
                sys.executable,
                "-m",
                "pytest",
                "../09-web-api-security/tests",
                "-x",
                "-q",
                "--tb=no",
                "-p",
                "no:cacheprovider",
            ],
            cwd=Path(tmp) / "backend",
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
        )
    failed = sorted(set(re.findall(r"^FAILED \S+::(\w+)", result.stdout, re.M)))
    # Exit code 1 means failing tests. Any other code (0, or 2 for a collection error) is not a kill.
    if result.returncode == 1 and failed and "ERROR " not in result.stdout:
        return True, f"KILLED   {name}  {what}  (caught by {failed[0]})"
    if result.returncode == 0:
        return False, f"SURVIVED {name}  {what}"
    return False, f"ERROR    {name}  {what}: pytest exit code {result.returncode}\n{result.stdout[-600:]}"


def main() -> int:
    if not os.environ.get("LAB_TEST_DATABASE_URL"):
        print("LAB_TEST_DATABASE_URL is not set: the tests would be skipped, so nothing could be shown.")
        return 2
    chosen = [m for m in MUTANTS if len(sys.argv) == 1 or m[0] in sys.argv[1:]]
    with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = []
        for ok, line in pool.map(run, chosen):
            print(line, flush=True)
            results.append(ok)
    print(f"{sum(results)} of {len(results)} mutants killed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

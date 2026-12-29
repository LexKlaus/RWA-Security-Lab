#!/usr/bin/env bash
# Phase 5 end-to-end run (E2E-P5-01..15, AC-08): the fictional users act through the portal's web server, then the
# running containers are checked for credentials the API must not have.
# Prerequisite: the stack is running (docker compose up -d --build --wait). Needs only Docker on the host.
set -euo pipefail
cd "$(dirname "$0")/../.."
status=0
report() { if [ "$1" = 0 ]; then echo "PASS  $2"; else echo "FAIL  $2"; status=1; fi; }

docker compose run --rm -T portal-e2e || status=1

# E2E-P5-13: neither the environment nor the mounted secrets of the API contain the database owner's password.
docker compose exec -T backend python - <<'PY' && rc=0 || rc=1
import os, pathlib
# GPG_KEY is the public release key id that the official Python image sets.
known = {"LAB_SECRETS_DIR", "GPG_KEY"}
names = {k for k in os.environ if any(w in k for w in ("PASSWORD", "SECRET", "KEY"))} - known
files = {p.name for p in pathlib.Path(os.environ["LAB_SECRETS_DIR"]).iterdir()}
assert not names, names
assert files == {"lab_db_password", "lab_data_key", "lab_webhook_secret"}, files
demo = pathlib.Path("/var/lib/lab/demo")  # an empty directory of the image; the volume must not be mounted
assert not demo.exists() or not list(demo.iterdir())
PY
report "$rc" "E2E-P5-13 API container holds no owner password and no demo credentials"

# E2E-P5-14: the API's own database account cannot bypass row-level security, read rows without a tenant context,
# change audit entries or create tables.
docker compose exec -T backend python - <<'PY' && rc=0 || rc=1
import psycopg
from app.config import get_settings
url = get_settings().database_url.get_secret_value()
with psycopg.connect(url, autocommit=True) as c:
    me = c.execute("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user").fetchone()
    assert me == ("rwa_app", False, False), me
    assert c.execute("SELECT count(*) FROM investors").fetchone()[0] == 0
    for sql in ("UPDATE audit_log SET actor = 'x'", "DELETE FROM audit_log", "CREATE TABLE t (i int)",
                "ALTER TABLE investors DISABLE ROW LEVEL SECURITY"):
        try:
            c.execute(sql)
        except psycopg.errors.InsufficientPrivilege:
            continue
        raise SystemExit(f"allowed: {sql}")
PY
report "$rc" "E2E-P5-14 database account of the API is restricted"

# E2E-P5-15: signed-in traffic left no password, one-time code, session token or personal data in the logs.
docker compose logs --no-color backend portal 2>&1 | grep -qE '__Host-rwa_session|XF-0012345|Fictional|"password"' && rc=1 || rc=0
report "$rc" "E2E-P5-15 container logs contain no session tokens or personal data"

exit "$status"

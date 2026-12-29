#!/usr/bin/env bash
# Positive control for the project Semgrep rules (test ID SEC-SG-01): a scan that reports 0 findings is only
# meaningful if the rules are known to fire. This writes deliberately bad fixtures to a temporary directory
# (outside the repository, so they never pollute repo scans) and requires every rule to match.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/contracts/src/identity"
# The fake key is assembled at runtime so that no key-shaped literal is committed (keeps Gitleaks/REPO-09 clean).
public_rpc_host="mainnet.infura"   # split so the committed script does not match the rule itself
fake_key="0x$(printf '1%.0s' $(seq 1 64))"
cat > "$tmp/bad_config.py" <<PY
import requests
RPC = "https://${public_rpc_host}.io/v3/placeholder"
PRIVATE_KEY = "${fake_key}"
requests.get("https://example.invalid", verify=False)
PY
cat > "$tmp/contracts/src/Bad.sol" <<'SOL'
pragma solidity ^0.8.20;
contract Bad { address owner; function f() external { require(tx.origin == owner, "no"); } }
SOL
cat > "$tmp/contracts/src/identity/BadRegistry.sol" <<'SOL'
pragma solidity 0.8.39;
contract BadRegistry { struct Investor { string legalName; bytes32 ref; } mapping(address => string) emails; }
SOL
mkdir -p "$tmp/backend/app/api" "$tmp/frontend/src"
cat > "$tmp/backend/app/api/bad_sql.py" <<'PY'
def find(conn, name):
    return conn.execute(f"SELECT * FROM users WHERE username = '{name}'")
PY
echo 'const A = () => <p dangerouslySetInnerHTML={{ __html: x }} />;' > "$tmp/frontend/src/Bad.tsx"
echo 'localStorage.setItem("token", t);' > "$tmp/frontend/src/bad.ts"
(cd "$tmp" && git init -q && git add -A)
out=$(cd "$tmp" && SEMGREP_ENABLE_VERSION_CHECK=0 semgrep scan --config "$root/.semgrep/" --metrics off \
      --disable-version-check --json 2>/dev/null)
expected="rwa-lab-hardcoded-private-key rwa-lab-portal-raw-html rwa-lab-portal-web-storage rwa-lab-public-rpc-url rwa-lab-python-requests-verify-false rwa-lab-solidity-floating-pragma rwa-lab-solidity-no-string-pii rwa-lab-solidity-tx-origin-auth rwa-lab-sql-built-from-data"
got=$(echo "$out" | python3 -c 'import json,sys; print(" ".join(sorted({r["check_id"].split(".")[-1] for r in json.load(sys.stdin)["results"]})))')
echo "expected: $expected"
echo "fired:    $got"
[ "$got" = "$expected" ] && echo "PASS SEC-SG-01 all project Semgrep rules fire on bad fixtures" || { echo "FAIL SEC-SG-01"; exit 1; }

#!/usr/bin/env bash
# End-to-end smoke test of the local development environment (test IDs ENV-E2E-*).
# Prerequisites: `docker compose up -d --build` has been run from the repository root, and Foundry is on PATH.
# The deployer key is read at runtime from Anvil's own start-up log (a public, well-known test key);
# it is never written to disk.
set -euo pipefail
cd "$(dirname "$0")/../.."

RPC="http://127.0.0.1:${ANVIL_HOST_PORT:-8545}"
API="http://127.0.0.1:${BACKEND_HOST_PORT:-8000}"
pass() { echo "PASS  $1"; }
fail() { echo "FAIL  $1"; exit 1; }

# ENV-E2E-01: Anvil answers with the lab chain id.
[ "$(cast chain-id --rpc-url "$RPC")" = "31337" ] && pass "ENV-E2E-01 anvil chain id is 31337" || fail "ENV-E2E-01"

# ENV-E2E-02: published ports are bound to loopback only.
if docker compose ps --format '{{.Ports}}' | grep -E '0\.0\.0\.0:|:::' >/dev/null; then
  fail "ENV-E2E-02 a port is published on a non-loopback interface"
else
  pass "ENV-E2E-02 all published ports bound to 127.0.0.1"
fi

# ENV-E2E-03: backend readiness reports chain and database ok.
ready=$(curl -fsS "$API/health/ready")
echo "$ready" | grep -q '"status":"ok"' && pass "ENV-E2E-03 backend ready: $ready" || fail "ENV-E2E-03 $ready"

# ENV-E2E-04: OpenAPI document is served.
curl -fsS "$API/openapi.json" | grep -q '"openapi"' && pass "ENV-E2E-04 OpenAPI document served" || fail "ENV-E2E-04"

# ENV-E2E-05: a guarded contract deploys to the local chain and is callable.
KEY=$(docker compose logs anvil 2>/dev/null | grep -A3 "Private Keys" | grep -oE '0x[0-9a-f]{64}' | head -1)
[ -n "$KEY" ] || fail "ENV-E2E-05 could not read Anvil test key from logs"
addr=$(cd contracts && forge script script/DeployLabSmoke.s.sol:DeployLabSmoke --rpc-url "$RPC" --broadcast \
        --private-key "$KEY" 2>&1 | grep -oE 'deployed at 0x[0-9a-fA-F]{40}' | awk '{print $3}')
unset KEY
[ -n "$addr" ] || fail "ENV-E2E-05 deployment failed"
cast call "$addr" "NOTICE()(string)" --rpc-url "$RPC" | grep -q "simulated environment" \
  && pass "ENV-E2E-05 LabSmokeTarget deployed at $addr and callable" || fail "ENV-E2E-05"

echo "All environment smoke tests passed."

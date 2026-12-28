#!/usr/bin/env bash
# Phase 2 end-to-end test (E2E-P2-01..10) against the LOCAL Anvil node.
#
# Prerequisites: Anvil running on 127.0.0.1:8545 (`make up`, or a plain `anvil`), Foundry and uv installed.
# Deploys the Phase 2 contracts with Anvil's unlocked development accounts, then runs the Python driver, which signs
# a reserve attestation with the public lab custodian key, onboards fictional investors and exercises mint,
# transfer, freshness and register reconciliation. Uses no private key of its own.
#
# Note: deploys a fresh set of contracts on every run; restart Anvil to start from an empty chain.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export LAB_RPC_URL="${LAB_RPC_URL:-http://127.0.0.1:8545}"
export LAB_EXPECTED_CHAIN_ID="${LAB_EXPECTED_CHAIN_ID:-31337}"
export LAB_ENVIRONMENT="${LAB_ENVIRONMENT:-local}"

case "$LAB_RPC_URL" in
  http://127.0.0.1:*|http://localhost:*) ;;
  *) echo "Refusing: LAB_RPC_URL must be a local Anvil node (CTL-33)" >&2; exit 2 ;;
esac

chain_id=$(cast chain-id --rpc-url "$LAB_RPC_URL")
if [ "$chain_id" != "$LAB_EXPECTED_CHAIN_ID" ]; then
  echo "Refusing: chain id $chain_id is not the lab chain $LAB_EXPECTED_CHAIN_ID" >&2
  exit 2
fi

mapfile -t ACCTS < <(cast rpc eth_accounts --rpc-url "$LAB_RPC_URL" | tr -d '[]"' | tr ',' '\n')
export LAB_ASSET_MANAGER="${ACCTS[1]}" LAB_REGISTRAR="${ACCTS[2]}" LAB_KYC_PROVIDER="${ACCTS[3]}"
export LAB_MINTER="${ACCTS[4]}" LAB_COMPLIANCE_OFFICER="${ACCTS[5]}" LAB_BURNER="${ACCTS[6]}"
export LAB_CUSTODIAN_SIGNER
LAB_CUSTODIAN_SIGNER=$(cd "$ROOT/backend" && uv run --frozen python -c \
  "from app.services.custodian import lab_custodian_address as a; print(a())")

echo "== Deploying Phase 2 contracts (admin ${ACCTS[0]})"
out=$(cd "$ROOT/contracts" && forge script script/DeployPhase2.s.sol:DeployPhase2 \
  --rpc-url "$LAB_RPC_URL" --broadcast --unlocked --sender "${ACCTS[0]}" 2>&1) || { echo "$out"; exit 1; }
for var in LAB_ASSET_REGISTRY LAB_RESERVE_VERIFICATION LAB_IDENTITY_REGISTRY LAB_COMPLIANCE LAB_RWA_CONTRACT; do
  value=$(grep -oE "${var}=0x[0-9a-fA-F]{40}" <<<"$out" | head -1 | cut -d= -f2)
  [ -n "$value" ] || { echo "$out"; echo "could not read $var from deploy output" >&2; exit 1; }
  export "$var=$value"
  echo "   $var=$value"
done

echo "== Running end-to-end checks"
cd "$ROOT/backend"
# Anvil's development accounts are 7..9 for the investors; the driver documents the mapping.
uv run --frozen python -m app.tools.por_e2e

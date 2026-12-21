#!/usr/bin/env bash
# Phase 3 end-to-end test (E2E-P3-01..10) against the LOCAL Anvil node: governed deployment, role audit, M-of-N
# approvals from simulated HSM signers with content verification, replay and quorum negatives, emergency pause,
# timelocked unpause, and the on-chain security-event trail (AC-02, AC-04, AC-09).
#
# Prerequisites: Anvil on 127.0.0.1:8545 (`make up`, or a plain `anvil`), Foundry and uv on the host.
# Uses Anvil's unlocked development accounts plus the PUBLIC lab approver and custodian keys; no private key of
# its own. Advances Anvil's clock by 2 days (evm_increaseTime). Restart Anvil to start from an empty chain.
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
export LAB_ISSUER="${ACCTS[1]}" LAB_ISSUER_2="${ACCTS[2]}" LAB_BURNER="${ACCTS[3]}" LAB_PAUSER="${ACCTS[4]}"
export LAB_COMPLIANCE_OFFICER="${ACCTS[5]}" LAB_REGISTRAR="${ACCTS[6]}" LAB_KYC_PROVIDER="${ACCTS[7]}"
eval "$(cd "$ROOT/backend" && uv run --frozen python -c '
from app.services.signer import lab_approver_address as a
from app.services.custodian import lab_custodian_address as c
for n in (1, 2, 3): print(f"export LAB_APPROVER_{n}={a(n)}")
print(f"export LAB_CUSTODIAN_SIGNER={c()}")')"

echo "== Deploying the governed Phase 3 system (deployer ${ACCTS[0]})"
out=$(cd "$ROOT/contracts" && forge script script/DeployGoverned.s.sol:DeployGoverned \
  --rpc-url "$LAB_RPC_URL" --broadcast --unlocked --sender "${ACCTS[0]}" 2>&1) || { echo "$out"; exit 1; }
for var in LAB_QUORUM LAB_TIMELOCK LAB_ASSET_REGISTRY LAB_RESERVE_VERIFICATION LAB_IDENTITY_REGISTRY \
           LAB_COMPLIANCE LAB_RWA_CONTRACT LAB_PROGRAMME_CONFIG LAB_DEPLOYER; do
  value=$(grep -oE "${var}=0x[0-9a-fA-F]{40}" <<<"$out" | head -1 | cut -d= -f2)
  [ -n "$value" ] || { echo "$out"; echo "could not read $var from deploy output" >&2; exit 1; }
  export "$var=$value"
  echo "   $var=$value"
done

echo "== Running end-to-end checks"
cd "$ROOT/backend"
uv run --frozen python -m app.tools.gov_e2e

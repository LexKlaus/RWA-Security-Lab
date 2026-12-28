#!/usr/bin/env bash
# Echidna 2.4.0 property run (ECH-01..07, CTL-18) in FORK mode against the LOCAL chain-A Anvil node.
#
# Run infrastructure/scripts/phase4-e2e.sh first: it deploys and exercises the Phase 4 system and writes the
# deployed addresses to contracts/echidna/generated/EchidnaTargets.sol. Echidna then forks chain A at its
# current block and fuzzes redemption, cancellation, rejection, NAV publication and time, acting as the
# investors, the settler and the oracle operator. Nothing is sent to the node; fork state is in memory.
#
# Needs: echidna 2.4.0 and crytic-compile on PATH, solc 0.8.39 as `solc` on PATH (or via solc-select).
# ECHIDNA_TEST_LIMIT overrides the call budget (default 20000 from echidna.yaml).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RPC="${LAB_RPC_URL:-http://127.0.0.1:8545}"
case "$RPC" in
  http://127.0.0.1:*|http://localhost:*) ;;
  *) echo "Refusing: $RPC is not a local Anvil node (CTL-33)" >&2; exit 2 ;;
esac
[ "$(cast chain-id --rpc-url "$RPC")" = 31337 ] || { echo "Refusing: chain A must be 31337" >&2; exit 2; }
[ -f "$ROOT/contracts/echidna/generated/EchidnaTargets.sol" ] || {
  echo "Missing contracts/echidna/generated/EchidnaTargets.sol: run infrastructure/scripts/phase4-e2e.sh first" >&2
  exit 2
}
echidna --version | grep -q "2.4.0" || { echo "Echidna 2.4.0 required (ADR-0003)" >&2; exit 2; }

block=$(cast block-number --rpc-url "$RPC")
cfg=$(mktemp)
work=$(mktemp -d)
trap 'rm -rf "$cfg" "$work"' EXIT
C="$ROOT/contracts"
grep -v '^cryticArgs' "$C/echidna/echidna.yaml" > "$cfg"
printf 'rpcUrl: "%s"\nrpcBlock: %s\n' "$RPC" "$block" >> "$cfg"
[ -n "${ECHIDNA_TEST_LIMIT:-}" ] && printf 'testLimit: %s\n' "$ECHIDNA_TEST_LIMIT" >> "$cfg"
# Compile with plain solc 0.8.39 (from PATH, never downloaded): run from an empty directory so that
# crytic-compile does not pick up the Foundry project (it would run `forge clean` and try to install solc).
printf 'cryticArgs: ["--compile-force-framework", "solc", "--solc-remaps", "%s", "--solc-args", "--allow-paths %s"]\n' \
  "@openzeppelin/contracts/=$C/lib/openzeppelin-contracts/contracts/ forge-std/=$C/lib/forge-std/src/" "$C" >> "$cfg"
solc --version | grep -q "0.8.39" || { echo "solc 0.8.39 must be on PATH as solc" >&2; exit 2; }

cd "$work"
echo "== Echidna fork run at chain-A block $block"
echidna "$C/echidna/RedemptionEchidna.sol" --contract RedemptionEchidna --config "$cfg"

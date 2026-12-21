#!/usr/bin/env bash
# Bounded formal check with the solc SMTChecker (CHC engine) on the core Phase 3 contracts (tests SMT-01/02).
#   SMT-01  ApprovalQuorum
#   SMT-02  RWAToken, including the abstract SeparationOfDuties it inherits
# Targets: assert, underflow, overflow, divByZero, outOfBounds, popEmptyArray.
# Result per contract: "proved safe", "unproved (timeout)" or "VIOLATION". Only a VIOLATION fails the script:
# the CHC engine often cannot finish on code with loops and external calls; unproved items are listed, not hidden.
#
# Needs: solc 0.8.39 (SOLC env var, else ~/.svm/0.8.39/solc-0.8.39, else `solc` on PATH) and z3 on PATH
# (solc >= 0.8.27 calls z3 as an external binary; `pip install z3-solver` provides it). Slow: minutes per contract.
# Usage: infrastructure/scripts/smt-check.sh [timeout_ms_per_query]   (default 20000)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TIMEOUT="${1:-20000}"
SOLC="${SOLC:-$HOME/.svm/0.8.39/solc-0.8.39}"
[ -x "$SOLC" ] || SOLC="$(command -v solc || true)"
[ -n "$SOLC" ] || { echo "solc 0.8.39 not found (set SOLC)" >&2; exit 2; }
command -v z3 >/dev/null || { echo "z3 not found on PATH (pip install z3-solver)" >&2; exit 2; }
"$SOLC" --version | grep -q "0.8.39" || { echo "need solc 0.8.39, got: $("$SOLC" --version | tail -1)" >&2; exit 2; }
echo "solc: $("$SOLC" --version | tail -1)"
echo "z3:   $(z3 --version)"
echo "per-query timeout: ${TIMEOUT} ms"

cd "$ROOT/contracts"
fail=0
check() {
  local id="$1" file="$2" contract="$3" out
  echo
  echo "== $id $contract ($file)"
  start=$(date +%s)
  out=$("$SOLC" --base-path . --include-path lib \
    @openzeppelin/contracts/=lib/openzeppelin-contracts/contracts/ \
    --evm-version osaka \
    --model-checker-engine chc \
    --model-checker-contracts "$file:$contract" \
    --model-checker-targets assert,underflow,overflow,divByZero,outOfBounds,popEmptyArray \
    --model-checker-timeout "$TIMEOUT" \
    --model-checker-show-unproved \
    "$file" 2>&1 >/dev/null || true)
  echo "$out" | grep -E "^(Warning|Error|Info)|-->|happens here|might happen" || true
  echo "elapsed: $(( $(date +%s) - start )) s"
  if echo "$out" | grep -q "^Error"; then
    echo "RESULT $id: ERROR (compilation or checker error)"; fail=1
  elif echo "$out" | grep -E "CHC: .* happens here" | grep -vq "might happen"; then
    echo "RESULT $id: VIOLATION (counterexample found)"; fail=1
  elif echo "$out" | grep -qE "might happen|unproved|could not be proved"; then
    echo "RESULT $id: unproved items (see above); no counterexample"
  else
    echo "RESULT $id: proved safe for the selected targets"
  fi
}

check SMT-01 src/governance/ApprovalQuorum.sol ApprovalQuorum
check SMT-02 src/token/RWAToken.sol RWAToken
exit $fail

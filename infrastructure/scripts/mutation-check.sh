#!/usr/bin/env bash
# Control-effectiveness check (MUT-01..21): switch off one security check at a time and confirm the Foundry suite
# FAILS. A mutant that "survives" (tests still pass) means the tests do not actually protect that control.
#
# Each mutant edits one source file in place and restores it immediately afterwards (also on Ctrl-C).
# Usage: infrastructure/scripts/mutation-check.sh      (from anywhere; needs forge and python3)
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT/contracts"

current=""
restore() { if [ -n "$current" ] && [ -f "$current.mutbak" ]; then mv "$current.mutbak" "$current"; fi; }
trap restore EXIT INT TERM

survived=0
mutant() {
  local id="$1" file="$2" from="$3" to="$4" what="$5"
  current="$file"
  cp "$file" "$file.mutbak"
  if ! FROM="$from" TO="$to" python3 - "$file" <<'PY'
import os, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
if s.count(os.environ["FROM"]) != 1:
    sys.exit(f"mutation anchor not found exactly once in {p}")
open(p, "w", encoding="utf-8").write(s.replace(os.environ["FROM"], os.environ["TO"]))
PY
  then
    echo "ERROR $id: could not apply mutant"; restore; current=""; survived=$((survived + 1)); return
  fi
  if forge test >/tmp/mutant-"$id".log 2>&1; then
    echo "SURVIVED $id  $what"
    survived=$((survived + 1))
  else
    failing=$(grep -cE '^\[FAIL' /tmp/mutant-"$id".log || true)
    echo "KILLED   $id  $what  ($failing failing test lines)"
  fi
  restore
  current=""
}

T=src/token/RWAToken.sol
R=src/reserves/ReserveVerification.sol
I=src/identity/IdentityRegistry.sol
C=src/identity/Compliance.sol

mutant MUT-01 "$T" "reserves.requireBacked(totalSupply() + amount);" "" "CTL-11 reserve check removed from mint"
mutant MUT-02 "$T" "if (!ok) revert RWAToken__TransferNotCompliant(reason);" "" "CTL-09 compliance result ignored"
mutant MUT-03 "$C" "if (from != address(0)) {" "if (false) {" "CTL-09 sender-side checks removed"
mutant MUT-04 "$R" "if (recovered != custodianSigner)" "if (false)" "CTL-12 signature not checked"
mutant MUT-05 "$R" "if (block.timestamp - a.asOf > freshnessWindow) {" "if (false) {" "CTL-12 freshness not checked at intake"
mutant MUT-06 "$R" "if (a.sequence != latest.sequence + 1) {" "if (false) {" "CTL-12 sequence (replay) not checked"
mutant MUT-07 "$R" "return _latest.sequence != 0 && block.timestamp - asOf <= freshnessWindow;" "return _latest.sequence != 0;" "CTL-11 accepted attestation never expires"
mutant MUT-08 "$I" "&& isTrustedIssuer(c.issuer, topic)" "" "CTL-08 issuer trust not re-checked"
mutant MUT-09 "$I" "!c.revoked && block.timestamp < c.expiresAt" "true" "CTL-08 revocation and expiry ignored"
mutant MUT-10 "$T" "_requireSameIdentity(r.lostWallet, r.newWallet);
        r.done = true;" "r.done = true;" "CTL-37 identity not re-checked at recovery execution"

# Phase 3 (Modules 04 and 05)
Q=src/governance/ApprovalQuorum.sol
S=src/governance/SeparationOfDuties.sol
P=src/governance/ProgrammeConfig.sol
G=script/GovernedDeployment.sol
mutant MUT-11 "$Q" "if (signer <= previous)" "if (false)" "CTL-03 duplicate/unsorted approvers accepted"
mutant MUT-12 "$Q" "if (nonceUsed[msg.sender][nonce]) revert ApprovalQuorum__NonceUsed(msg.sender, nonce);

        bytes32 digest" "bytes32 digest" "CTL-04 nonce (replay) not checked"
mutant MUT-13 "$Q" "if (block.timestamp > deadline)" "if (false)" "CTL-04 expiry not checked"
mutant MUT-14 "$Q" "abi.encode(OPERATION_TYPEHASH, target, dataHash, requester, nonce, deadline)" "abi.encode(OPERATION_TYPEHASH, target, dataHash, address(0), nonce, deadline)" "CTL-04 requester not bound into the signed digest"
mutant MUT-15 "$Q" "if (!isRequester[msg.sender]) {
            revert ApprovalQuorum__NotRequester(msg.sender);
        }
        if (target" "if (target" "CTL-03 anyone may submit approved operations"
mutant MUT-16 "$S" "if (conflict) revert" "if (false) revert" "CTL-02 separation of duties not enforced"
mutant MUT-17 "$P" "_disableInitializers();" "" "CTL-35 implementation initialiser left open"
mutant MUT-18 "$P" "function _authorizeUpgrade(address) internal view override onlyRole(DEFAULT_ADMIN_ROLE) {}" "function _authorizeUpgrade(address) internal view override {}" "CTL-35 anyone may upgrade"
mutant MUT-19 "$T" "function unpause() external onlyRole(DEFAULT_ADMIN_ROLE)" "function unpause() external onlyRole(PAUSER_ROLE)" "CTL-07 pauser can unpause"
mutant MUT-20 "$T" "function pause() external onlyRole(PAUSER_ROLE)" "function pause() external onlyRole(COMPLIANCE_ROLE)" "CTL-01 pause guarded by the wrong role"
mutant MUT-21 "$G" "s.token.renounceRole(DEFAULT_ADMIN_ROLE, d);" "" "CTL-06 deployer keeps token admin (no timelock)"

echo
if [ "$survived" -eq 0 ]; then echo "All mutants killed."; else echo "$survived mutant(s) survived or failed to apply."; fi
exit "$survived"

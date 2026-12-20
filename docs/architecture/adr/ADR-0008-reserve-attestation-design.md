# ADR-0008 Reserve attestation design

- Status: Accepted (2026-12-20, Phase 2)

**Context.** Module 02 must stop issuance that is not backed by eligible reserves (SR-12) using custodian data the
chain cannot see (SR-13), and must not overstate what such a proof shows (TM-006).

**Decision.**

1. The custodian signs an **EIP-712** `ReserveAttestation(custodianId, sequence, asOf, recordCount, merkleRoot,
   eligibleReserveValue)`. The domain binds chain id and the `ReserveVerification` address, so a signature cannot
   be replayed on another deployment or chain. OpenZeppelin `ECDSA` refuses malleable (high-s) signatures.
2. **Submission is permissionless**; the signature is the authority. This removes a privileged "reporter" role.
3. **Freshness and order:** `sequence` must be exactly last + 1 and `asOf` strictly newer and not in the future;
   an attestation older than the freshness window (1 hour to 7 days, default 24 h) is refused at intake and stops
   counting once it ages past the window. The token's `mint` calls `requireBacked(totalSupply + amount)`.
4. **Merkle commitment** over every statement line, leaf = `keccak256(keccak256(abi.encode(positionId, assetId,
   accountId, quantity, marketValue)))` (double hash, sorted-pair inner nodes, compatible with OpenZeppelin
   `MerkleProof`). Holders and auditors can prove a position is included (`verifyHolding`).
5. The **total is signed, not computed on-chain**. The chain cannot sum leaves it never sees. Independent
   reconciliation (CTL-13) recomputes the total from the lines, the issuer's book and reference prices and flags
   any difference. Python and Solidity encodings are pinned together by a cross-language fixture (POR-X-01..05).
6. The lab signing key is derived from a public label so runs are reproducible. It is labelled as a lab key
   everywhere; a real deployment would sign in an HSM (Module 04).

**Consequences.** Replay, rollback, staleness, wrong-signer and tamper attacks are refused on-chain. What remains
is trust in the custodian's completeness and pricing, which the design makes visible rather than hiding: scenario
S02-07 (prices inflated 10%) passes every cryptographic check and is caught only by independent valuation.
Key rotation and the freshness window are admin functions; they move behind the governance timelock in Phase 3.

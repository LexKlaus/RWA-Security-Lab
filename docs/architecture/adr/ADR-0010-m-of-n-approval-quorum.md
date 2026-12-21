# ADR-0010 On-chain M-of-N approval quorum with EIP-712 operations

- Status: Accepted (2026-12-21, Phase 3)

**Context.** SR-06/SR-07 require that no single person can request, approve and execute issuance or configuration
changes. Options: (a) an off-chain approval service that hands one signer key to a transaction sender, (b) a
general-purpose multisig wallet (e.g. Safe), (c) a small purpose-built quorum contract.

**Decision.** (c) `ApprovalQuorum`: approvers sign an EIP-712 `Operation(target, dataHash, requester, nonce,
deadline)` under a domain bound to the chain id and the contract address; a registered requester submits the call
with at least `threshold` (minimum 2) signatures sorted by signer address. Requesters and approvers are disjoint.
Nonces are per requester and single-use; deadlines are at most 7 days ahead; targets are allow-listed; membership
and threshold change only by the quorum itself. The quorum holds MINTER_ROLE and is the only proposer/canceller of
the timelock (ADR-0011). Each approver signs through a simulated HSM signer that decodes the calldata and compares
it with what the approver was shown (CTL-05).

**Consequences.** The control is enforced on-chain, so a compromised off-chain service cannot mint alone. The
contract is small enough to test exhaustively (SIG-SC-01..22, fuzzing, mutation). It is not a Safe replacement: no
modules, no ETH handling, no EIP-1271 contract signers. A real deployment would more likely use an audited
multisig with an equivalent policy layer; the lab builds its own to make each property visible and testable.

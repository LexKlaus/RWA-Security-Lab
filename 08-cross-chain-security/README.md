# Module 08 - Cross-Chain Settlement Security

> **Status: implemented in Phase 4 (2026-12-28).** All results below come from executed runs; raw outputs are in
> [`docs/reports/phase-4-evidence/`](../docs/reports/phase-4-evidence/). Both chains are local Anvil nodes (31337
> and 31338); every bridge, attester key, trade and account is fictional. Nothing here is investment, legal or
> audit advice, and nothing here is a production bridge design.

## 1. Executive Summary

Bridges are where tokenization meets its largest historical losses: forged messages, replayed messages and
signer-key compromise. This module moves the simulated bond token between two local chains and settles a trade
across them, and then tries to break both:

- **Authenticated, unique, replay-proof messages** (CTL-19). Chain A locks tokens, chain B mints them, and back:
  burn on B, release on A. A message is an EIP-712 structure that binds both chains, both endpoints, a nonce,
  sender, recipient and amount; its hash is the message id on both chains. The destination accepts it only from
  its fixed peer, only once, and only with 2 of 3 attester signatures.
- **Finality and source integrity** (CTL-38, partial). Simulated attesters read the source chain from two RPC
  sources, wait for 3 confirmations, recompute the id, and refuse on disagreement or after a reorg. The relayer
  holds no key.
- **Supply reconciliation** (CTL-20). From the events of both chains: locked on A equals supply on B plus messages
  in flight. Forged, replayed and altered messages and stale in-flight transfers are reported.
- **Delivery versus payment** (CTL-39). A bond leg on chain A and a cash leg on chain B are exchanged with one
  secret through hash-time-locked escrows; an off-chain coordinator refuses timeout plans that would let one leg
  settle without the other.

Results: 26 Solidity tests (including 1 fuzz test and 3 cross-language tests) plus 3 bridge invariants, 24 Python
tests, 6 of the 12 two-chain end-to-end checks (including a simulated reorg), and 5 mutants of this module's
controls, all killed.

## 2. Business Context

Example Issuer Bank (fictional) issues the bond on chain A (its own permissioned network in the simulation) and a
partner platform wants to distribute it on chain B, where cash is also tokenized. The bank must show that tokens on
chain B are always backed one-to-one by tokens locked on chain A, that a message cannot be forged or replayed, and
that a cross-chain trade never leaves one party with both the asset and the money.

| Stakeholder | What they need from this module |
|---|---|
| Issuer | Supply on both chains reconciles to the register at any time |
| Distributor and investors (simulated) | Transfers either complete or can be completed; no double minting |
| Trading counterparties | DvP: neither leg settles alone |
| Auditor / supervisor | Attester governance, limits, and an event trail on both chains |

## 3. Technical Background

- **Lock-and-mint / burn-and-release.** The canonical asset stays locked on its home chain; a representation is
  minted elsewhere and burned to come back. Conservation is the whole security property.
- **Message verification.** Options range from light clients (verify the source chain's consensus) to M-of-N
  attesters (a committee signs observed events). The lab uses attesters because it can simulate them locally;
  their keys become the critical asset.
- **Replay and domain separation.** A message must not be accepted twice, nor on another chain or endpoint. EIP-712
  domains bind signatures to one destination contract and chain.
- **Finality.** A source event can disappear in a reorg. Acting before enough confirmations mints tokens for a
  lock that no longer exists.
- **HTLC DvP.** Two escrows locked with the same hash; revealing the secret to claim one leg lets the other party
  claim the other. Correct timeout ordering (the leg claimed first expires first, with a margin) is essential.

## 4. System Architecture

```mermaid
flowchart LR
    subgraph A["Chain A (31337)"]
        TA[RWAToken]
        EA[BridgeEndpoint - Lock mode]
        HA[HashTimeLockEscrow]
    end
    subgraph B["Chain B (31338)"]
        TB[BridgedRWAToken - allow-list]
        EB[BridgeEndpoint - Burn mode]
        HB[HashTimeLockEscrow]
        CB[LabCash]
    end
    subgraph OFF["Off-chain (simulated)"]
        AT["3 attesters: 2 RPC sources each, 3 confirmations"]
        RL[Relayer - no key]
        RC[Supply reconciliation]
        DC[DvP coordinator]
    end
    TA -->|send: lock| EA
    EA -.->|MessageSent| AT
    AT -->|2-of-3 EIP-712 signatures| RL
    RL -->|receiveMessage| EB
    EB -->|mint| TB
    TB -->|send: burn| EB
    EB -.->|MessageSent| AT
    RL -->|receiveMessage: release| EA
    EA -.-> RC
    EB -.-> RC
    HA <-.->|same hashlock| HB
    DC -.->|checks timeouts before reveal| HB
```

| Component | Code | Role |
|---|---|---|
| Bridge endpoint | [`contracts/src/bridge/BridgeEndpoint.sol`](../contracts/src/bridge/BridgeEndpoint.sol) | Lock or burn mode; EIP-712 messages; M-of-N attesters; replay set; per-message cap; pause |
| Bridged token | [`contracts/src/bridge/BridgedRWAToken.sol`](../contracts/src/bridge/BridgedRWAToken.sol) | Representation on chain B; only the endpoint mints/burns; allow-list |
| HTLC escrow | [`contracts/src/bridge/HashTimeLockEscrow.sol`](../contracts/src/bridge/HashTimeLockEscrow.sol) | One per chain, no admin |
| Attesters and relayer | [`backend/app/services/bridge_relayer.py`](../backend/app/services/bridge_relayer.py) | Finality, two-source check, reorg detection, sorted attestations |
| Message encoding | [`backend/app/crypto/bridge.py`](../backend/app/crypto/bridge.py) | Python EIP-712, checked byte for byte against Solidity (BRG-X) |
| Reconciliation | [`backend/app/services/xchain_reconciliation.py`](../backend/app/services/xchain_reconciliation.py) | Supply equation and break codes |
| DvP coordinator | [`backend/app/services/dvp.py`](../backend/app/services/dvp.py) | Leg checks, timeout margin, reveal window |
| Two-chain demo | [`infrastructure/scripts/phase4-e2e.sh`](../infrastructure/scripts/phase4-e2e.sh) | Deploys both chains, runs E2E-P4-01..12 |
| Design decision | [ADR-0016](../docs/architecture/adr/ADR-0016-bridge-and-dvp-design.md) | Attested lock-and-mint and HTLC DvP |

## 5. Security Threats

| Threat | Description | Inherent | How this module tests it |
|---|---|---|---|
| TM-030 | Replayed or duplicated cross-chain settlement message | 15 High | BRG-SC-03, BRG-X-03, INV-12, XRC-PY-04, E2E-P4-09 |
| TM-031 | Forged cross-chain message from an unauthorised relayer | 15 High | BRG-SC-04..08, 14; BRG-PY-09; E2E-P4-09 |
| TM-032 | Settlement acted on before source-chain finality | 10 High | BRG-PY-05, 08; E2E-P4-08, 10 |
| TM-033 | Partial DvP settlement leaves one leg executed | 12 High | DVP-SC-01..08; DVP-PY-01..07; E2E-P4-12 |
| TM-042 | Tampered or wrong RPC data drives off-chain decisions | 8 Medium | BRG-PY-06, 07; E2E-P4-10 |

## 6. Security Assumptions

1. At most one of the three attesters is compromised. Two colluding attesters can mint on chain B (bounded by the
   per-message cap and detected by reconciliation); this is the bridge's central trust assumption.
2. The two RPC sources an attester uses are independent (different providers or own nodes).
3. Three confirmations represent finality on the lab chains. Real chains need their own figure (or a finality
   gadget); Anvil has no natural reorgs, so the lab simulates one with snapshot and revert.
4. Chain B eligibility is a simple allow-list kept by a compliance officer; it does not replicate the identity
   registry of chain A (simplification).
5. DvP counterparties run the coordinator's checks before locking or revealing; the contracts cannot force it.

## 7. Security Controls

| Control | Status | What was built | Evidence |
|---|---|---|---|
| CTL-19 Cross-chain message authentication, unique ids and replay protection | **implemented** | EIP-712 message bound to both chains and endpoints; fixed peer; `processed[id]`; 2-of-3 sorted, malleability-checked signatures; per-message cap; pause | BRG-SC-01..14, F1; BRG-X-01..03; INV-11..12; BRG-PY-01..04, 09..12; MUT-32..34; E2E-P4-08, 09 |
| CTL-20 Finality threshold and cross-chain supply reconciliation | **implemented** | Confirmation depth in attesters; reconciliation of both chains from events | XRC-PY-01..05; INV-11, 13; E2E-P4-11 |
| CTL-38 Event confirmation depth and RPC cross-checking | partial | Attesters sign only after 3 confirmations on two sources and refuse on disagreement or reorg; alerting is Module 10 | BRG-PY-05..08; E2E-P4-08, 10 |
| CTL-39 Atomic DvP settlement with escrow and timeout | **implemented** | HTLC escrow per chain; coordinator refuses plans with a margin under 6 hours and late reveals | DVP-SC-01..08; DVP-PY-01..07; MUT-35, 36; E2E-P4-12 |

## 8. Test Environment

| Item | Version / setting |
|---|---|
| Foundry / solc / EVM | v1.10.1 / 0.8.39 / osaka; OpenZeppelin v5.7.0; forge-std v1.18.0 |
| Two chains in Foundry tests | One EVM, `vm.chainId(31337/31338)` switched per call so EIP-712 domains and guards behave as on two nodes |
| Two chains end to end | Two Anvil nodes (`docker compose --profile crosschain up -d`, or started by the Docker test runner) |
| Bridge parameters | 3 attesters, threshold 2, 3 confirmations, 1,000,000 per message |
| DvP parameters | Margin 6 hours, reveal window 30 minutes, escrow timeouts 1 hour to 7 days |
| Where run | Cloud sandbox (Linux x86_64), 2026-12-28; Docker test runner `crosschain` stage also run with no network. Lex's Windows machine: see [PROGRESS.md](../PROGRESS.md) |

Reproduce: `make test` (or `docker compose --profile tests run --rm --build tests`), `make e2e-phase4`,
`make bridge-fixture`, `make mutation`.

## 9. Security Test Cases

| Test ID | Security objective | Threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| BRG-SC-01/02 | Lock-and-mint and burn-and-release with 2-of-3 attesters | - | Lifecycle deployment | Balances move; locked == supply B | As expected | [forge-test.txt](../docs/reports/phase-4-evidence/forge-test.txt) | Pass | - |
| BRG-SC-03 | Replay refused | TM-030 | Delivered message | `AlreadyProcessed` | As expected | same | Pass | - |
| BRG-SC-04 | Forged message (no lock) refused | TM-031 | Non-attester keys | `NotAttester` | As expected | same | Pass | - |
| BRG-SC-05 | One attester, or one signature twice, is not a quorum | TM-031 | - | `BelowThreshold` / not increasing | As expected | same | Pass | - |
| BRG-SC-06/07 | Signature for another destination useless; wrong destination or unknown source refused | TM-030/031 | - | Reverts | As expected | same | Pass | - |
| BRG-SC-08 | Any field change invalidates signatures | TM-031 | Tampered fields | Refused | As expected | same | Pass | - |
| BRG-SC-09/10 | Per-message cap both ways; pause stops both directions, only governance unpauses | TM-030/031 | - | As specified | As expected | same | Pass | - |
| BRG-SC-11 | Permissioning survives the bridge (no allow-list, no mint; retry after onboarding) | - | Recipient not allowed on B | Delivery fails, later succeeds | As expected | same | Pass | - |
| BRG-SC-12/13 | Only the endpoint mints; peer fixed once; deployer holds nothing; config validated | TM-031 | - | As specified | As expected | same | Pass | - |
| BRG-SC-14 | High-s (malleable) signature refused | TM-031 | Flipped s | `InvalidSignature` | As expected | same | Pass | - |
| BRG-SC-F1 | Random round trips conserve supply | TM-030 | 256 runs | locked == supply B | Held | same | Pass | - |
| BRG-X-01..03 | Python id, domain and digest equal Solidity; Python delivery processed; replay refused | TM-030/031 | Fixture from the Python relayer | As specified | As expected | same | Pass | Regenerate with `make bridge-fixture` when the message changes |
| DVP-SC-01..06, 08 | One secret settles both legs; wrong secret, late claim, double settlement and bad timeouts refused; ids unique | TM-033 | Two escrows | As specified | As expected | same | Pass | - |
| DVP-SC-07 | With a bad timeout order the seller can end with both legs | TM-033 | Cash expires after bond | Seller claims late, buyer too late | As expected | same | Pass (demonstration) | Enforce the margin (DVP-PY-02) |
| INV-11..13 | Locked == supply B + in flight; no message delivered twice; bridged units backed one-to-one | TM-030/031 | Handler incl. replay attempts, 64 x 32 | Hold | Held | same | Pass | - |
| BRG-PY-01..04 | Type hash, field binding, lab-chain restriction, key derivation | TM-031 | - | As specified | As expected | [pytest-backend.txt](../docs/reports/phase-4-evidence/pytest-backend.txt) | Pass | - |
| BRG-PY-05..08 | Sign only after depth on both sources; lagging or disagreeing source and reorg block signing | TM-032/042 | In-memory chains | FINALITY / RPC_MISMATCH / REORGED | As expected | same | Pass | - |
| BRG-PY-09..11 | Forged log id, wrong route and over-limit refused; each id signed once; relayer needs threshold and sorts | TM-031 | - | As specified | As expected | same | Pass | - |
| BRG-PY-12 | Cross-language fixture is current | - | Committed fixture | Equal to a fresh render | Equal | same | Pass | - |
| XRC-PY-01..05 | Supply equation with in-flight messages; forged, replayed, altered and stale transfers reported | TM-030/033 | Synthetic events | As specified | As expected | same | Pass | Run after every batch and daily |
| DVP-PY-01..07 | Leg checks, margin, reveal window, buyer deadline, status classification, unsafe policies refused | TM-033 | - | As specified | As expected | same | Pass | - |
| E2E-P4-08 | Attesters wait for 3 confirmations on 2 RPC sources; 2-of-3 delivery by an unprivileged relayer | TM-032 | Two Anvil nodes | As specified | Pass | [e2e-phase4.txt](../docs/reports/phase-4-evidence/e2e-phase4.txt) | Pass | - |
| E2E-P4-09 | Replayed, forged and tampered deliveries refused on chain B | TM-030/031 | - | As specified | Pass | same | Pass | - |
| E2E-P4-10 | Reorg (snapshot and revert) drops a message: no attestation; disagreeing RPC source blocks signing | TM-032/042 | - | REORGED; RPC_MISMATCH | Pass | same | Pass | - |
| E2E-P4-11 | Burn-and-release, then reconciliation of both chains from events | TM-030 | - | Balanced, no breaks | Pass | same | Pass | - |
| E2E-P4-12 | Cross-chain DvP: unsafe plan refused; both legs settle with one secret | TM-033 | - | SETTLED | Pass | same | Pass | - |
| MUT-32..36 | Removing replay set, attester check, destination check or either HTLC timeout check fails the suite | All | Mutation script | Killed | 5/5 killed | [mutation-check.txt](../docs/reports/phase-4-evidence/mutation-check.txt) | Pass | - |

## 10. Expected Results

- No message is processed twice, on any chain; no message is processed without 2 valid attester signatures over
  exactly its content and destination.
- Bridged supply on chain B never exceeds what is locked on chain A; the difference is exactly the messages in
  flight.
- Attesters never sign an event that is not final on both of their sources, or that a reorg removed.
- A DvP either settles both legs or both parties can refund; plans that allow one-leg settlement are refused before
  any secret is revealed.

## 11. Actual Results

Executed on 2026-12-28 in the cloud sandbox, and the end-to-end run again inside the Docker test runner with no
network. See [PROGRESS.md §3d](../PROGRESS.md) for the whole-project table.

| Suite | Result |
|---|---|
| Module 08 Solidity (BridgeEndpoint 15, cross-language 3, HTLC DvP 8) | **26 passed**, 0 failed |
| Bridge invariants INV-11..13 | Held |
| Module 08 Python (BRG-PY 12, XRC-PY 5, DVP-PY 7) | **24 passed**, 0 failed |
| Two-chain end-to-end E2E-P4-08..12 (and role audit 01) | 6 passed (whole run 12/12) |
| Mutation check MUT-32..36 | 5 of 5 killed |

Findings during development (real, not staged):

1. **The cross-language check passed first time, and that is the point of having it.** The Python attesters and
   the Solidity endpoint were written separately from the same type string; BRG-X-01..03 would have caught any
   difference in field order, domain or signature encoding.
2. **A reorg is invisible to the relayer, not to a careful attester.** After the simulated reorg the relayer's
   cached observation still looked valid; only re-checking the block hash at signing time (REORGED) stops it. An
   attester must re-verify at the moment it signs, not when it first saw the event.
3. **DvP safety is a timing policy.** DVP-SC-07 shows the contracts behaving exactly as written while the buyer
   loses: the seller reveals at the last moment and the buyer's lock on the other chain has already expired. The
   coordinator's margin rule (DVP-PY-02) is the control; the code alone is not.
4. **A malformed signature crashed our own test, not the contract.** Decoding a 97-byte signature with
   `abi.decode` reverted inside the test; the test now extracts r, s and v explicitly (BRG-SC-14).

## 12. Residual Risks

- **Attester quorum compromise** (2 of 3 keys) can mint on chain B up to the per-message cap per message, with no
  per-period limit. Reconciliation detects it; nothing stops it in time. Production bridges add rate limits,
  delays for large transfers, and stronger verification (light clients, proofs).
- **Monitoring and alerting** for reconciliation breaks and RPC disagreements are not wired to any alerting yet
  (Module 10, CTL-29/CTL-38).
- **Chain B eligibility** is an allow-list, not the identity registry; investor status can diverge between chains.
- **HTLC limits.** DvP depends on counterparties following the timing policy and being online before the timeout;
  secrets are public once revealed.
- **Liveness.** Messages that never get attestations stay in flight; reconciliation flags them, but there is no
  automated refund path for a stuck lock.
- TM-032, TM-033 and TM-042 stay above target until monitoring and incident response exist. TM-030 and TM-031 now
  have every listed control implemented.

## 13. Financial Institution Implications

- Treat a bridge as a **custody arrangement**: the attesters (or whatever verifies messages) effectively hold the
  locked assets. Their key management, independence and limits belong in the same risk framework as custodians.
- Require **conservation reconciliation** across chains as a daily control, with breaks escalated like a cash
  break.
- Finality is a policy parameter with legal weight (settlement finality); document it per chain.
- For cross-chain DvP, prefer a design where both legs are on one ledger or a trusted settlement agent; where HTLCs
  are used, encode the timing policy in operating procedures and tooling.

## 14. References

- EIP-712 (typed structured data signing); OpenZeppelin Contracts v5.7.0 (`EIP712`, `ECDSA`, `Pausable`,
  `ReentrancyGuard`); hash time-locked contracts (HTLC) literature; OWASP SCSVS (BRIDGE, CRYPTO); ISO/IEC
  27001:2022 Annex A 8.24, 8.16, 5.33; NIST CSF 2.0 PR.DS, DE.CM
- Lab: [ADR-0016](../docs/architecture/adr/ADR-0016-bridge-and-dvp-design.md), [Module 04](../04-signature-security/README.md)
  (EIP-712 approvals), [Module 07](../07-vault-security/README.md), [running the tests](../docs/RUNNING_TESTS.md)

## 15. LinkedIn Article Draft

See [docs/articles/08-cross-chain-security.md](../docs/articles/08-cross-chain-security.md) (300-500 words, length
checked by REPO-11).

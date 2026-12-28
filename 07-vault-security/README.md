# Module 07 - Vault, Redemption and Accounting Security

> **Status: implemented in Phase 4 (2026-12-28).** All results below come from executed runs; raw outputs are in
> [`docs/reports/phase-4-evidence/`](../docs/reports/phase-4-evidence/). Every investor, fund, amount and account in
> this module is fictional and runs on local chains (31337/31338). Nothing here is investment, legal or audit
> advice.

## 1. Executive Summary

Investors redeem the simulated bond token for simulated cash at the NAV from Module 06. The question an auditor
asks is simple: can anyone be paid twice, be paid more than the token is worth, or drain cash promised to someone
else? This module builds the redemption flow and attacks its accounting:

- **Request state machine** (CTL-16). `RedemptionQueue` follows the request -> claimable -> claim pattern of
  ERC-7540 (as a concept): every request has a unique id, tokens are escrowed on request, the payout is fixed at
  approval from the oracle NAV (rounded down), the cash is reserved, and it can be claimed exactly once.
- **Liquidity limits** (CTL-17). An approval is refused if it exceeds the cash not already reserved for others or
  the daily cap; only governance changes the cap. The settler cannot choose the price or the amount.
- **Accounting invariants** (CTL-18). A Foundry invariant suite (7 invariants across Modules 06-08) and an Echidna
  2.4.0 property run (7 properties, 50,000 calls against the deployed system) check that cash always covers what was
  promised, escrow equals pending requests, and nobody is paid twice.
- **ERC-4626 inflation attack.** A separate liquidity vault (`TreasuryVault`) demonstrates the first-depositor
  donation attack on a naive vault and its mitigation with a decimals offset.
- **Traceability** (TM-029). An off-chain ledger rebuilds every request's history from events and flags breaks.

Results: 24 Solidity tests (including 2 fuzz tests) plus the shared invariant suite, 4 Python tests, 5 Echidna
properties of this module, 3 of the 12 two-chain end-to-end checks, and 4 mutants of this module's controls, all
killed.

## 2. Business Context

Example Issuer Bank (fictional) offers daily redemption of the tokenized bond fund at NAV, subject to available cash
and a daily cap, as many money-market and short-duration funds do. Paying the same redemption twice, or paying from
cash reserved for another investor, would be a loss and a conduct issue. A redemption run must be handled in order,
not by whoever calls first.

| Stakeholder | What they need from this module |
|---|---|
| Investors (simulated) | A request id, a fair price fixed at approval, payment exactly once |
| Operations (settler) | A clear queue; no way to misprice even by mistake |
| Treasury | Hard limits on daily outflows; cash promised is never double-booked |
| Auditor | Full history of every request, reconstructible from the chain |

## 3. Technical Background

- **ERC-4626** standardises tokenized vaults: deposit assets, receive shares; redeem shares, receive assets, all
  synchronous and priced from the vault's own balance.
- **ERC-7540** extends ERC-4626 with asynchronous requests (request, then claim once fulfilled). Real-world asset
  funds need this because settlement depends on off-chain cash and a published NAV.
- **Inflation (donation) attack.** On an empty ERC-4626 vault an attacker deposits 1 wei, donates a large amount
  directly, and the next depositor's shares round down to zero. OpenZeppelin's mitigation is virtual shares via a
  decimals offset, which makes the attack unprofitable.
- **Invariant testing.** A handler performs random sequences of valid and invalid actions by different actors;
  after every step the fuzzer checks properties that must always hold. Echidna does the same with its own engine.

## 4. System Architecture

```mermaid
sequenceDiagram
    participant I as Investor (fictional)
    participant Q as RedemptionQueue
    participant O as NavOracle
    participant S as Settler
    participant T as RWAToken
    I->>Q: requestRedeem(shares) - tokens escrowed, id returned
    S->>Q: approve(id)
    Q->>O: tryPrice()
    O-->>Q: ok, NAV (or reason: request stays Pending)
    Q->>Q: payout = shares x NAV rounded down, check liquidity and daily cap, reserve cash
    Q->>T: burn escrowed tokens (BURNER_ROLE granted by governance)
    I->>Q: claim(id) - reserved cash paid once
    I->>Q: claim(id) again - refused
```

| Component | Code | Role |
|---|---|---|
| Redemption queue | [`contracts/src/vault/RedemptionQueue.sol`](../contracts/src/vault/RedemptionQueue.sol) | State machine, pricing at NAV, liquidity and cap |
| Liquidity vault | [`contracts/src/vault/TreasuryVault.sol`](../contracts/src/vault/TreasuryVault.sol) | OpenZeppelin ERC-4626 with decimals offset 6 |
| Simulated cash | [`contracts/src/settlement/LabCash.sol`](../contracts/src/settlement/LabCash.sol) | 6-decimal payment token, issued by a cash agent |
| Invariant suite | [`contracts/test/invariant/LifecycleInvariant.t.sol`](../contracts/test/invariant/LifecycleInvariant.t.sol) | Handler across redemption, NAV, time and bridge |
| Echidna harness | [`contracts/echidna/RedemptionEchidna.sol`](../contracts/echidna/RedemptionEchidna.sol) | Fork-mode properties against the deployed system |
| Redemption ledger | [`backend/app/services/redemption_ledger.py`](../backend/app/services/redemption_ledger.py) | History and break detection from events |
| Design decision | [ADR-0015](../docs/architecture/adr/ADR-0015-async-redemption-queue.md) | Why approval is an operations role bounded by NAV and caps |

## 5. Security Threats

| Threat | Description | Inherent | How this module tests it |
|---|---|---|---|
| TM-026 | Redemption settled twice | 15 High | RED-SC-01..03, 10; INV-09; ECH-03; RED-PY-02; E2E-P4-03 |
| TM-027 | Share price manipulation through donation or rounding | 12 High | VLT-SC-01..04, F1; RED-SC-F1; DEC-SC-F2; ECH-05 |
| TM-028 | Redemption run exceeding available liquidity | 12 High | RED-SC-06..08, 17; INV-07; ECH-01 |
| TM-029 | Pending redemption requests not traceable | 9 Medium | RED-SC-14, 18; RED-PY-01, 04; E2E-P4-07 |

## 6. Security Assumptions

1. The NAV from Module 06 is either trustworthy or flagged as unusable; the queue does not second-guess it.
2. Cash for redemptions is funded into the queue by the (simulated) cash agent; the lab does not model the bank
   account behind it.
3. The settler is an operations role, not governance and not a minter (enforced on-chain by separation of duties;
   role audit checks across contracts).
4. Investors keep their identity verified while a request is open; a request from a frozen wallet is a compliance
   decision (reject), not an accounting one.
5. OpenZeppelin v5.7.0 `ERC4626`, `SafeERC20` and `ReentrancyGuard` behave as documented.

## 7. Security Controls

| Control | Status | What was built | Evidence |
|---|---|---|---|
| CTL-16 Redemption request state machine with unique request ids | **implemented** | Pending -> Claimable -> Claimed once; cancel and reject paths; event at every step | RED-SC-01..04, 09..14, 18, F1; INV-07..09; ECH-01..03; RED-PY-01..04; MUT-27; E2E-P4-03, 07 |
| CTL-17 Liquidity limits and redemption caps | **implemented** | Available liquidity excludes reserved cash; daily cap; cap changes only via quorum + timelock | RED-SC-06..08, 17; RBAC-SC-03; MUT-29 |
| CTL-18 Accounting invariants verified by fuzz and invariant tests | **implemented** | Foundry invariants INV-07..13; Echidna ECH-01..07 in fork mode; rounding down on payouts; vault decimals offset | INV-07..13; ECH-01..07; VLT-SC-01..04, F1; MUT-30, 31 |

## 8. Test Environment

| Item | Version / setting |
|---|---|
| Foundry / solc / EVM | v1.10.1 / 0.8.39 / osaka; OpenZeppelin v5.7.0; forge-std v1.18.0 |
| Fuzz / invariants | 256 fuzz runs and 64 x 32 invariant runs locally; 1024 and 256 x 32 in CI and the Docker runner |
| Echidna | 2.4.0 with crytic-compile 0.4.2, fork mode, 50,000 calls, seed 21057 (ADR-0013) |
| Python | 3.13, uv-locked backend environment |
| Chains | Two local Anvil nodes, 31337 and 31338; daily cap 2,000,000 simulated cash |
| Where run | Cloud sandbox (Linux x86_64), 2026-12-28. Lex's Windows machine: see [PROGRESS.md](../PROGRESS.md) |

Reproduce: `make test` (or `docker compose --profile tests run --rm --build tests`), `make e2e-phase4`,
`make echidna`, `make mutation`.

## 9. Security Test Cases

| Test ID | Security objective | Threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| RED-SC-01 | Full lifecycle pays once at NAV | TM-026 | NAV published, cash funded | Paid `shares x NAV` rounded down | As expected | [forge-test.txt](../docs/reports/phase-4-evidence/forge-test.txt) | Pass | - |
| RED-SC-02/03 | Second claim and second approval refused | TM-026 | Claimed / approved request | `WrongStatus` | As expected | same | Pass | - |
| RED-SC-04 | Only the receiver claims | TM-026 | - | `NotReceiver` | As expected | same | Pass | - |
| RED-SC-05 | Tripped breaker keeps the request Pending | TM-022 | Breaker tripped | `NavUnavailable(3)` | As expected | same | Pass | - |
| RED-SC-06/07 | Approval beyond unreserved cash refused; reserved cash not reusable | TM-028 | Low liquidity | `InsufficientLiquidity` | As expected | same | Pass | - |
| RED-SC-08 | Daily cap enforced and reset the next day | TM-028 | Cap reached | `DailyCapExceeded`; next day ok | As expected | same | Pass | - |
| RED-SC-09..11 | Owner cancels pending; approved cannot be cancelled; settler reject returns tokens | TM-026 | - | As specified | As expected | same | Pass | - |
| RED-SC-12, 17 | Only the settler approves or rejects; only governance sets the cap; settler cannot be admin | TM-028 | - | Authorisation errors | As expected | same | Pass | - |
| RED-SC-13..15 | Unknown/zero requests refused; ids unique and sequential; dust that pays 0 refused | TM-029 | - | As specified | As expected | same | Pass | - |
| RED-SC-16 | Token pause stops requests and approvals | TM-028 | Token paused | `EnforcedPause` | As expected | same | Pass | - |
| RED-SC-18 | Every transition is an event | TM-029 | - | 5 event types asserted | As expected | same | Pass | - |
| RED-SC-F1 | Payout never exceeds value at NAV | TM-027 | 256 runs | No counter-example | None found | same | Pass | - |
| VLT-SC-01 | Inflation attack succeeds on a naive vault | TM-027 | Test-only naive vault | Victim gets 0 shares | Victim lost the deposit | same | Pass (demonstration) | Never deploy an unmitigated vault |
| VLT-SC-02 | Same attack fails on `TreasuryVault` | TM-027 | Offset 6 | Victim not diluted; attacker loses | Victim 999,999.750001 of 1,000,000; attacker recovers 500,000.125 of a 1,000,000 donation | same | Pass | - |
| VLT-SC-03, F1, 04 | Rounding favours the vault; deposit-redeem never profits; offset is 6 | TM-027 | - | As specified | As expected | same | Pass | - |
| INV-07..09 | Cash covers reserved claims; escrow equals pending; each request paid at most once | TM-026/028 | Handler 64 x 32 (CI 256 x 32) | Hold | Held | same | Pass | - |
| ECH-01..05 | Same properties plus no approval without NAV and payout priced at NAV, against the deployed system | TM-026/027/028 | Fork of chain A after the e2e run | Hold | Held over 50,000 calls; a sanity variant confirmed the fuzzer paid claims, published NAVs and reset the breaker | [echidna.txt](../docs/reports/phase-4-evidence/echidna.txt), [echidna-sanity.txt](../docs/reports/phase-4-evidence/echidna-sanity.txt) | Pass | - |
| RED-PY-01..04 | Ledger rebuilt from events; double settlement, claim without approval, amount drift and totals mismatch flagged | TM-026/029 | Synthetic events | As specified | As expected | [pytest-backend.txt](../docs/reports/phase-4-evidence/pytest-backend.txt) | Pass | Run the ledger daily against the chain |
| E2E-P4-03, 07 | On Anvil: redemption paid once, second claim refused; ledger from events matches chain | TM-026/029 | Two Anvil nodes | As specified | 2/2 pass | [e2e-phase4.txt](../docs/reports/phase-4-evidence/e2e-phase4.txt) | Pass | - |
| MUT-27, 29..31 | Removing the status check, the cap, round-down or the vault offset fails the suite | All | Mutation script | Killed | 4/4 killed | [mutation-check.txt](../docs/reports/phase-4-evidence/mutation-check.txt) | Pass | - |

## 10. Expected Results

- A redemption request is paid at most once, only to its receiver, and only after approval at a usable NAV.
- The payout never exceeds the value of the shares at the NAV; rounding always favours the queue.
- Cash reserved for approved requests is never available for another approval; the daily cap holds.
- Tokens held by the queue always equal the shares of pending requests.
- On the mitigated vault, a donation attack costs the attacker and does not dilute the next depositor.
- Every request's history can be rebuilt from on-chain events alone.

## 11. Actual Results

Executed on 2026-12-28 in the cloud sandbox. See [PROGRESS.md §3d](../PROGRESS.md) for the whole-project table.

| Suite | Result |
|---|---|
| Module 07 Solidity (RedemptionQueue 19, TreasuryVault 5) | **24 passed**, 0 failed |
| Shared invariant suite (INV-07..13 and a sanity test) | **8 passed**; 64 runs x 2,048 calls locally |
| Module 07 Python (RED-PY-01..04) | **4 passed**, 0 failed |
| Echidna 2.4.0 ECH-01..07, 50,000 calls | **7 of 7 properties held** (ECH-07 is a static check, see residual risks) |
| Two-chain end-to-end E2E-P4-03, 07 | 2 passed (whole run 12/12) |
| Mutation check MUT-27, 29..31 | 4 of 4 killed |

Findings during development (real, not staged):

1. **The vault mitigation was over-claimed in our own first draft.** The first assertion expected the attacker to
   recover less than 0.1 % of the donation. The measured result is about 50 %: the decimals offset protects the
   victim (not diluted) and makes the attack a loss for the attacker, but it does not destroy the donation. The
   test and the contract documentation now state the measured behaviour.
2. **Echidna cannot deploy the lab contracts.** Its EVM reports a fixed chain id and has no chain-id cheatcode, so
   `LabNetworkGuard` refuses every deployment. Rather than weaken the guard, Echidna runs in fork mode against the
   deployed system (ADR-0013). A first fork run reached no NAV updates because Echidna starts its own clock; the
   harness now moves the clock to the forked chain's latest NAV, and a sanity variant proves the fuzzer actually
   pays claims, publishes NAVs and resets the breaker.
3. **Our helper reused an attestation timestamp.** Two issuances in the same second failed because the reserve
   attestation must be newer than the last one. The fixture now advances time by one second before attesting.

## 12. Residual Risks

- **Settler discretion.** A compromised settler cannot misprice, but can approve pending requests early, reject
  them or let them wait (fairness and availability). Request order is not enforced on-chain.
- **Cash funding is off-chain.** If the cash agent does not fund the queue, redemptions wait; the lab shows the
  limit, not the treasury process.
- **ERC-7540 concept only.** The queue is not an ERC-7540 implementation; integrations expecting the standard
  interface would need an adapter.
- **Donation effects** on the liquidity vault are reduced, not removed (finding 1).
- **Echidna depends on the e2e state** and a running node; Foundry invariants cover the same properties without it. ECH-07 (bridge escrow equals locked) only guards the deployed state: the harness has no bridge actions, so it cannot change during the run; bridge conservation is tested by INV-11..13 and E2E-P4-08..11. Adding bridge actions to the harness is a follow-up (Echidna cannot change chain id, ADR-0013).
- TM-026, TM-028 and TM-029 stay above target until audit logging (CTL-28) and monitoring (CTL-29) exist. TM-027
  now has every listed control implemented.

## 13. Financial Institution Implications

- Asynchronous redemption with a fixed price at approval is the on-chain form of a fund's dealing cycle; the
  control evidence (state machine, caps, invariants) maps directly to fund operations controls.
- Ask for **invariants, not only unit tests**, in any smart-contract review that touches money: "cash always covers
  promises" is the sentence a treasurer understands.
- Keep the redemption ledger as a daily reconciliation between chain and books (like the register reconciliation in
  Module 02).
- Gate liquidity parameters (caps) through the same change process as other treasury limits.

## 14. References

- ERC-4626 (Tokenized Vaults), ERC-7540 (Asynchronous ERC-4626 Tokenized Vaults); OpenZeppelin Contracts v5.7.0
  ERC-4626 inflation-attack guidance; Echidna 2.4.0 documentation (fork mode, properties); OWASP SCSVS (DEFI,
  ARCH); ISO/IEC 27001:2022 Annex A 8.26, 8.29; NIST CSF 2.0 PR.DS, ID.RA
- Lab: [ADR-0013](../docs/architecture/adr/ADR-0013-phase4-toolchain-and-echidna-fork-mode.md),
  [ADR-0015](../docs/architecture/adr/ADR-0015-async-redemption-queue.md), [Module 06](../06-oracle-security/README.md),
  [running the tests](../docs/RUNNING_TESTS.md)

## 15. LinkedIn Article Draft

See [docs/articles/07-vault-security.md](../docs/articles/07-vault-security.md) (300-500 words, length checked by
REPO-11).

# Module 06 - Oracle and Asset Valuation Security

> **Status: implemented in Phase 4 (2026-12-28).** All results below come from executed runs; raw outputs are in
> [`docs/reports/phase-4-evidence/`](../docs/reports/phase-4-evidence/). Every fund, bond, price and account in this
> module is fictional and runs on local chains (31337/31338). Nothing here is investment, valuation, legal or
> audit advice.

## 1. Executive Summary

Redemptions of the simulated bond token are priced at a net asset value (NAV) per token. If that number is stale,
manipulated or wrongly scaled, investors are paid the wrong amount. This module builds a NAV oracle that would
rather stop than guess:

- **Checked publication** (CTL-14). `NavOracle` accepts an update only if it is the next round, not future-dated,
  newer than the last, not older than 1 day, at most 18 decimals (normalised to 18) and inside governed bounds
  (0.50 to 1.50 per unit in the lab).
- **Circuit breaker** (CTL-14). A move of more than 5 % against the last NAV is not stored: it trips a breaker and
  emits an event. Only governance (2-of-3 quorum plus the 2-day timelock) can reset it, with a confirmed NAV.
- **Safe state** (CTL-15). Consumers call `tryPrice()`, which never reverts and says why there is no usable NAV
  (none yet, stale, breaker tripped). The redemption queue then simply leaves requests Pending.
- **Decimal discipline** (CTL-14, SR-16). A `Decimals` library makes every precision change explicit and states the
  rounding direction; a test shows that mixing an 8-decimal price with 6-decimal amounts naively misprices by 10^8.
- **Off-chain first line.** The NAV publisher computes the NAV from a fictional bond book, compares it with an
  independent second source and refuses (or escalates) before anything reaches the chain.

Results: 23 Solidity tests (including 2 fuzz tests), 12 Python test cases, 1 invariant and 1 Echidna property,
5 of the 12 two-chain end-to-end checks, and 5 mutants of this module's controls, all killed.

## 2. Business Context

Example Fund Administrator (fictional) calculates the NAV of the bond portfolio behind the token once a day. The
issuer must show a supervisor that a wrong NAV cannot silently reach investors, and that if valuation is in doubt
the platform stops pricing redemptions instead of inventing a price.

| Stakeholder | What they need from this module |
|---|---|
| Investors (simulated) | Redemption at a fair, current NAV, never at a stale or erroneous one |
| Fund administrator | A clear publishing interface that rejects obvious mistakes immediately |
| Operations / risk | A defined safe state and a governed way back to normal |
| Auditor | Every accepted NAV and every rejection attributable on-chain |

## 3. Technical Background

- **Push oracle with a single publisher.** A tokenized fund NAV is an operator's calculation, not a market price;
  a decentralised price feed does not apply. The risk moves to the publisher's key and process.
- **Freshness.** A price has an "as of" time. Using it after its validity window is a classic oracle bug (stale
  rounds). The lab checks freshness at publication and again at use.
- **Deviation circuit breaker.** A jump that is larger than the asset can plausibly move (a short-dated government
  bond fund moving 5 % in a day) is more likely an error or an attack than news.
- **Decimals.** Tokens and prices use fixed-point integers with different decimals (6 for the token and cash, 8 for
  a feed-style price, 18 internally). Forgetting a conversion multiplies or divides by powers of ten.
- **Rounding direction.** When precision is lost, the lab rounds payouts down and amounts owed up, so it never pays
  more than it owes.

## 4. System Architecture

```mermaid
flowchart LR
    BOOK[Fictional bond book] --> PUB[NAV publisher service]
    ADM[Second source: administrator NAV] --> PUB
    PUB -->|"PUBLISH: publish(round, price, decimals, asOf)"| ORA[NavOracle]
    PUB -.->|"HOLD or ESCALATE"| OPS[Operations]
    ORA -->|"tryPrice(): ok or reason"| RQ[RedemptionQueue]
    GOV["Quorum 2-of-3 + timelock 2 days"] -->|"resetCircuitBreaker, setConfig"| ORA
    ORA -->|"NavAccepted, CircuitBreakerTripped, CircuitBreakerReset"| LOG[On-chain event trail]
```

| Component | Code | Role |
|---|---|---|
| NAV oracle | [`contracts/src/oracle/NavOracle.sol`](../contracts/src/oracle/NavOracle.sol) | Checks, breaker, safe-state query, governed reset |
| Decimals library | [`contracts/src/oracle/Decimals.sol`](../contracts/src/oracle/Decimals.sol) | `rescale` and `valueAt` with explicit rounding |
| NAV publisher | [`backend/app/services/nav_publisher.py`](../backend/app/services/nav_publisher.py) | NAV from the book, pre-flight checks, second source, escalation |
| Deployment | [`contracts/script/LifecycleDeployment.sol`](../contracts/script/LifecycleDeployment.sol) | Oracle administered by the timelock from its constructor |
| Design decision | [ADR-0014](../docs/architecture/adr/ADR-0014-nav-oracle-safe-state.md) | Reject or trip, never guess |

## 5. Security Threats

| Threat | Description | Inherent | How this module tests it |
|---|---|---|---|
| TM-022 | Stale NAV used for issuance or redemption pricing | 16 High | ORA-SC-05, 09, 15; NAV-PY-04; ECH-04; E2E-P4-04 |
| TM-023 | Manipulated or erroneous valuation update | 15 High | ORA-SC-06..08, F1; NAV-PY-04, 06; INV-10; ECH-06; E2E-P4-05 |
| TM-024 | Decimal or unit mismatch in valuation | 15 High | ORA-SC-02, 03; DEC-SC-01..04, F1, F2; NAV-PY-02, 05; E2E-P4-02 |
| TM-025 | Oracle unavailability halts operations without a safe state | 9 Medium | ORA-SC-09..11, 15; E2E-P4-04..06 |

## 6. Security Assumptions

1. The oracle operator key is held by the fund administrator and is not a governance or minting key (enforced:
   the oracle refuses to give one account both admin and operator roles; role audit checks the rest).
2. The second source used by the publisher is independent of the first (a different team or system).
3. Bounds and deviation limits are set by governance to values that fit the asset (a short-dated government bond
   fund in the lab). Wrong limits are a configuration risk, not something the contract can detect.
4. Block timestamps on the lab chains are honest. On a public chain a validator can shift them slightly.
5. Someone watches `CircuitBreakerTripped` and stale-NAV states (Module 10 will automate this).

## 7. Security Controls

| Control | Status | What was built | Evidence |
|---|---|---|---|
| CTL-14 Oracle freshness, bounds, deviation circuit breaker and decimal normalisation | **implemented** | On-chain checks at publication; breaker; `Decimals` library; off-chain pre-flight with second source | ORA-SC-01..09, 12..14, 16, F1; DEC-SC-01..04, F1, F2; NAV-PY-01..06; INV-10; ECH-06; MUT-22..26; E2E-P4-02, 05 |
| CTL-15 Documented safe state and fallback when valuation is untrusted | **implemented** | `tryPrice()` never reverts and returns a reason; queue leaves requests Pending; governed reset with confirmed NAV | ORA-SC-07..11, 15; RED-SC-05; ECH-04; MUT-25, 28; E2E-P4-04..06 |

## 8. Test Environment

| Item | Version / setting |
|---|---|
| Foundry / solc / EVM | v1.10.1 / 0.8.39 / osaka; OpenZeppelin v5.7.0; forge-std v1.18.0 |
| Fuzz | 256 runs locally, 1024 in CI and the Docker runner |
| Echidna | 2.4.0, fork mode against the chain-A Anvil node, 50,000 calls (ADR-0013) |
| Python | 3.13, uv-locked backend environment |
| Chains | Two local Anvil nodes, 31337 and 31338; timelock 2 days; NAV staleness 1 day |
| Where run | Cloud sandbox (Linux x86_64), 2026-12-28. Lex's Windows machine: see [PROGRESS.md](../PROGRESS.md) |

Reproduce: `make test` (or `docker compose --profile tests run --rm --build tests`), `make e2e-phase4`,
`make echidna`, `make mutation`.

## 9. Security Test Cases

| Test ID | Security objective | Threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| ORA-SC-01 | A valid NAV is accepted and usable | - | Governed deployment | `NavAccepted`; `tryPrice` ok | As expected | [forge-test.txt](../docs/reports/phase-4-evidence/forge-test.txt) | Pass | - |
| ORA-SC-02/03 | Decimals normalised to 18; more than 18 refused | TM-024 | - | 8-decimal input stored as 18; 19+ reverts | As expected | same | Pass | - |
| ORA-SC-04 | Rounds are sequential | TM-023 | - | Skipped or repeated round refused | As expected | same | Pass | - |
| ORA-SC-05 | Future-dated, older and too-old updates refused | TM-022 | - | Each reverts with its reason | As expected | same | Pass | - |
| ORA-SC-06 | Out-of-bounds NAV refused | TM-023 | Bounds 0.5-1.5 | `OutOfBounds` | As expected | same | Pass | - |
| ORA-SC-07/08 | A jump over 5 % trips the breaker and is not stored; exactly 5 % is accepted | TM-023 | Last NAV known | Breaker tripped, last NAV unchanged | As expected | same | Pass | - |
| ORA-SC-09 | A NAV older than 1 day is not usable | TM-022 | Time advanced | `tryPrice` returns STALE | As expected | same | Pass | Monitor staleness (Module 10) |
| ORA-SC-10/11 | Only governance resets the breaker, with an in-bounds, fresh, confirmed NAV | TM-025 | Breaker tripped | Operator refused; quorum + timelock reset works | As expected | same | Pass | - |
| ORA-SC-12..14 | Operator publishes, governance configures, neither can be both; invalid config refused | TM-023 | - | As specified | As expected | same | Pass | - |
| ORA-SC-15 | Safe state keeps redemptions pending | TM-025 | Stale NAV | Approval reverts `NavUnavailable(STALE)` | As expected | same | Pass | - |
| ORA-SC-16 | Every accepted round is an event | TM-023 | - | `NavAccepted` with operator | As expected | same | Pass | - |
| ORA-SC-F1 | Whatever is published, a stored NAV is within bounds and the deviation limit | TM-023 | 256 runs | No counter-example | None found | same | Pass | - |
| DEC-SC-01..03 | Rescaling and valuation round in the stated direction | TM-024 | - | Payouts down, charges up | As expected | same | Pass | - |
| DEC-SC-04 | A naive 8-decimal x 6-decimal mix misprices | TM-024 | Naive formula | Result off by 10^8 | Off by 10^8 | same | Pass (demonstration) | Always go through `Decimals` |
| DEC-SC-F1/F2 | Round trips never create value; payout never exceeds charge | TM-024 | 256 runs | No counter-example | None found | same | Pass | - |
| NAV-PY-01 | NAV computed from the fictional book | - | Book of 2 bonds | 0.993000 | 0.993000 | [pytest-backend.txt](../docs/reports/phase-4-evidence/pytest-backend.txt) | Pass | - |
| NAV-PY-02 | Python decimal helpers equal the Solidity library | TM-024 | Same numbers as DEC-SC-02 | Equal | Equal | same | Pass | - |
| NAV-PY-03 | Valid update published with the next round | - | - | PUBLISH round 5 | As expected | same | Pass | - |
| NAV-PY-04 (7 cases) | Future, too old, not newer, bad decimals, out of bounds, no second source, sources disagree | TM-022/023 | - | HOLD with the reason | As expected | same | Pass | - |
| NAV-PY-05 | A decimal labelling mistake is caught before publishing | TM-024 | 8-decimal value labelled 6 | HOLD OUT_OF_BOUNDS | As expected | same | Pass | - |
| NAV-PY-06 | Large moves and tripped breakers are escalated, not published | TM-023 | -8.6 % move | ESCALATE | As expected | same | Pass | - |
| INV-10 | Random publishing never stores an out-of-bounds NAV | TM-023 | Handler, 64 x 32 | Holds | Held | [forge-test.txt](../docs/reports/phase-4-evidence/forge-test.txt) | Pass | - |
| ECH-04, ECH-06 | No approval without a usable NAV; stored NAV within bounds | TM-022/023 | Fork of chain A | Properties hold | Held over 50,000 calls | [echidna.txt](../docs/reports/phase-4-evidence/echidna.txt) | Pass | - |
| E2E-P4-02 | Publish after two-source check; decimal mistake held off-chain and refused on-chain | TM-024 | Two Anvil nodes | As specified | Pass | [e2e-phase4.txt](../docs/reports/phase-4-evidence/e2e-phase4.txt) | Pass | - |
| E2E-P4-04..06 | Stale NAV and tripped breaker stop approvals; governed reset resumes them | TM-022/023/025 | Two Anvil nodes | As specified | 3/3 pass | same | Pass | - |
| MUT-22..26 | Removing staleness, bounds, breaker, use-time staleness or normalisation fails the suite | All | Mutation script | Killed | 5/5 killed | [mutation-check.txt](../docs/reports/phase-4-evidence/mutation-check.txt) | Pass | - |

## 10. Expected Results

- No NAV outside the governed bounds, older than the staleness window or from a skipped round is ever stored.
- A jump larger than the deviation limit trips the breaker and is never used.
- When no trustworthy NAV exists, redemptions wait; nothing is priced, nothing reverts unexpectedly.
- Only governance, with delay, can resume after a breaker trip.
- Every precision change is explicit and rounds against the payer of the lab (the lab never overpays).

## 11. Actual Results

Executed on 2026-12-28 in the cloud sandbox. See [PROGRESS.md §3d](../PROGRESS.md) for the whole-project table.

| Suite | Result |
|---|---|
| Module 06 Solidity (NavOracle 17, Decimals 6) | **23 passed**, 0 failed |
| Module 06 Python (NAV-PY-01..06, 12 cases) | **12 passed**, 0 failed |
| Invariant INV-10, Echidna ECH-04/06 | Held |
| Two-chain end-to-end E2E-P4-02, 04, 05, 06 (and role audit 01) | 5 passed (whole run 12/12) |
| Mutation check MUT-22..26 | 5 of 5 killed |

Findings during development (real, not staged):

1. **A rejected round must not consume its number.** The first version of the breaker test expected the next
   round to be 3 after a tripped round 2. The oracle correctly does not store a tripped update, so the next valid
   round is still 2; the test was wrong, not the contract.
2. **A governed reset races the staleness window.** With a 2-day timelock and a 1-day staleness window, a confirmed
   NAV dated at scheduling time is stale by the time it executes and is refused. The confirmed NAV is therefore
   dated at execution time when it is scheduled (ORA-SC-10, E2E-P4-06). A production design should make this an
   explicit parameter of the governance procedure.
3. **Test helper gotcha.** Reading a constant inside `vm.expectRevert(...)` consumed the preceding `vm.prank`; the
   constants are now read first (ORA-SC-15).

## 12. Residual Risks

- **Single publisher.** A compromised operator key can publish any in-bounds value within 5 % of the last one, each
  day. Bounds, the breaker and the off-chain second source limit the damage; detection of a slow drift is a
  monitoring task (Module 10, CTL-29).
- **Availability cost.** A genuine large move stops redemptions until governance confirms it. That is intended,
  but the procedure and its duration must be agreed with investors.
- **No on-chain fallback price** by design (ADR-0014).
- **Timestamp trust** on non-lab chains.
- TM-022, TM-023 and TM-025 stay above their target residual until monitoring (CTL-29) and incident response
  (CTL-30) exist. TM-024 now has every listed control implemented.

## 13. Financial Institution Implications

- Treat the NAV publisher as a critical production process: segregated keys, four-eyes on parameter changes, and a
  reconciliation against the administrator's official NAV.
- Write the safe state down before launch: who decides to stop pricing, who confirms a NAV, how investors are told.
- Bounds and deviation limits are risk parameters; review them like any other limit.
- Precision bugs are silent and large. Require explicit units and rounding in code reviews.

## 14. References

- OpenZeppelin Contracts v5.7.0 (`Math.mulDiv`, `AccessControl`); OWASP SCSVS (ORACLE, ARCH); Chainlink data feed
  documentation on stale rounds (background reading); ISO/IEC 27001:2022 Annex A 8.26, 5.29; NIST CSF 2.0 PR.DS,
  RS.MI
- Lab: [ADR-0014](../docs/architecture/adr/ADR-0014-nav-oracle-safe-state.md), [Module 07](../07-vault-security/README.md),
  [running the tests](../docs/RUNNING_TESTS.md)

## 15. LinkedIn Article Draft

See [docs/articles/06-oracle-security.md](../docs/articles/06-oracle-security.md) (300-500 words, length checked by
REPO-11).

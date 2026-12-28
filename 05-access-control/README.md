# Module 05 - Smart Contract Access Control and Governance

> **Status: implemented in Phase 3 (2026-12-21).** All results below come from executed runs; raw outputs are in
> [`docs/reports/phase-3-evidence/`](../docs/reports/phase-3-evidence/). Every issuer, account and key in this module
> is fictional and runs on a local chain (31337). Nothing here is investment, legal or audit advice.

## 1. Executive Summary

After Phase 2 the deployer key could still do everything: grant roles, change compliance, rotate the reserve
signer, unpause. This module removes that single point of control and proves it is gone:

- **Least privilege** (CTL-01). A [role matrix](role-matrix.yaml) names, for every privileged function on every
  contract, who may call it. A test calls **43 privileged functions as each of 17 actors (731 calls)**: the
  authorised holder succeeds and emits its event, everyone else is refused.
- **Separation of duties** (CTL-02). `RWAToken` refuses to grant a role that conflicts with one the account already
  holds (8 pairs, e.g. admin with minter, minter with burner). A role audit checks conflicts *across* contracts.
- **Governance timelock** (CTL-06). Every admin role sits with an OpenZeppelin `TimelockController` (2-day delay).
  Its only proposer and canceller is the 2-of-3 `ApprovalQuorum` from Module 04; anyone may execute once the delay
  has passed. The deployer holds no role after deployment.
- **Emergency pause** (CTL-07). An independent pauser can stop all balance changes at once but cannot unpause;
  unpausing needs 2-of-3 approval plus the delay. A [runbook](runbooks/emergency-pause.md) describes the procedure.
- **Upgrade safety** (CTL-35). Only one contract, `ProgrammeConfig`, is upgradeable (UUPS); upgrades go through the
  timelock, initialisers are locked, and a storage-layout check fails CI if a new version moves existing variables.

Results: 34 Solidity tests (unit, fuzz, invariants, role matrix), 20 Python tests, 6 of the 10 Anvil end-to-end
steps, and 6 mutants of this module's controls, all killed.

## 2. Business Context

Example Issuer Bank (fictional) must show a supervisor that no individual, including its own platform engineers,
can change who may mint, freeze, recover or upgrade without a second and third person and a notice period. The
same requirement exists for core banking parameter changes; this module applies it to contracts.

| Stakeholder | What they need from this module |
|---|---|
| Board / risk committee | Assurance that privileged power is split and that changes are visible before they happen |
| Operations | Clear roles, an emergency stop that works in minutes, and a defined path back |
| Investors (simulated) | A notice period in which they can see a pending change |
| Auditor | A complete, testable mapping of role to function, and an event for every privileged action |

## 3. Technical Background

- **OpenZeppelin `AccessControl`.** Roles are `bytes32` ids; each role has an admin role. `DEFAULT_ADMIN_ROLE` can
  grant everything, so whoever holds it is the real owner.
- **`TimelockController`.** Proposers `schedule` a call with a delay; after it, executors `execute` it; cancellers
  can cancel during the delay. When the timelock is its own admin, changing the delay or the proposers also has to
  wait out the delay.
- **Separation of duties in code.** OpenZeppelin has no SoD primitive. The lab's `SeparationOfDuties` overrides
  `_grantRole` and reverts if the account already holds a role declared as conflicting. This covers one contract;
  cross-contract conflicts are covered by the off-chain role audit.
- **Pausable.** One flag checked in the token's balance-change hook, so every mint, burn, transfer and recovery stops.
- **Upgradeability.** UUPS proxies keep state in the proxy and delegate to an implementation. The risks are an
  unprotected `upgradeTo`, an open initialiser on the implementation, and storage collisions when a new version
  reorders variables. The lab keeps token, compliance, reserves, quorum and timelock **non-upgradeable** (ADR-0012).

## 4. System Architecture

```mermaid
flowchart LR
    subgraph People["People (fictional)"]
        ISS[Issuer: requester]
        APP[3 approvers: simulated HSM]
        PAU[Pauser]
        CO[Compliance officer]
        BUR[Burner]
    end
    Q[ApprovalQuorum 2-of-3]
    TL[TimelockController 2-day delay]
    TOK[RWAToken]
    REG[Identity registry and compliance]
    RV[Reserve verifier]
    PC[ProgrammeConfig UUPS proxy]
    ISS -->|execute with 2 signatures| Q
    APP -.->|EIP-712 approvals| Q
    Q -->|MINTER_ROLE: mint| TOK
    Q -->|only proposer and canceller: schedule| TL
    TL -->|DEFAULT_ADMIN of all, RECOVERY_AGENT, RESERVE_ADMIN, upgrades| TOK
    TL --> REG
    TL --> RV
    TL --> PC
    PAU -->|pause only| TOK
    CO -->|freeze, onboard, propose recovery| TOK
    CO --> REG
    BUR -->|burn on redemption| TOK
```

| Component | Code | Role |
|---|---|---|
| Governed deployment | [`contracts/script/GovernedDeployment.sol`](../contracts/script/GovernedDeployment.sol) | Wires every role per the matrix; deployer renounces all |
| Separation of duties | [`contracts/src/governance/SeparationOfDuties.sol`](../contracts/src/governance/SeparationOfDuties.sol) | Conflicting-role refusal on grant |
| Token | [`contracts/src/token/RWAToken.sol`](../contracts/src/token/RWAToken.sol) | 8 conflict pairs; pause; `Issued`/`Redeemed` events name the actor |
| Upgradeable config | [`contracts/src/governance/ProgrammeConfig.sol`](../contracts/src/governance/ProgrammeConfig.sol) | The only UUPS contract; upgrade authorised by the timelock |
| Role matrix | [`role-matrix.yaml`](role-matrix.yaml) | Single source of truth, checked against source, tests and the live chain |
| Role audit | [`backend/app/services/role_audit.py`](../backend/app/services/role_audit.py) | Reads role holders from a chain and reports drift and conflicts |
| Storage-layout check | [`tools/storage-layout/check_layout.py`](../tools/storage-layout/check_layout.py) | Compares `forge inspect storageLayout` with the committed snapshot |

## 5. Security Threats

| Threat | Description | Inherent | How this module tests it |
|---|---|---|---|
| TM-001 | Unauthorised minting through a compromised minter key | 15 High | Minter is the quorum contract (RBAC-SC-01, GOV-SC-08, INV-06) |
| TM-018 | Single administrator holds all roles | 20 Critical | GOV-SC-01, SOD-SC-01..05, F1, RBAC-SC-02, RA-PY-02, E2E-P3-01/09 |
| TM-019 | Malicious or faulty contract upgrade | 15 High | UPG-SC-01..09, UPG-LAYOUT-01..03, SL-PY-01..06 |
| TM-020 | Pause function abused or unavailable | 12 High | PAU-SC-01..05, E2E-P3-07/08 |
| TM-021 | Privileged action without attributable record | 9 Medium | Event asserted on every authorised call in RBAC-SC-01; E2E-P3-10 |

## 6. Security Assumptions

1. The three approvers are independent people with independent keys (Module 04). Two colluding approvers can
   schedule anything; the 2-day delay and monitoring are the controls against that.
2. Someone watches the timelock during the delay (Module 10 will automate this). A delay nobody reads only slows
   attacks down.
3. The pauser is reachable around the clock and is not a governance member (enforced on-chain for the token).
4. OpenZeppelin v5.7.0 `AccessControl`, `TimelockController` and `UUPSUpgradeable` behave as documented; the lab
   tests the wiring, not the library.
5. Lab chains only (31337/31338); the deployment script refuses others.

## 7. Security Controls

| Control | Status | What was built | Evidence |
|---|---|---|---|
| CTL-01 Role-based access control (least privilege) | **implemented** | Role matrix for 43 privileged functions; governed deployment; deployer renounces everything | RBAC-SC-01/02; RM-PY-01..08; RA-PY-01..06; E2E-P3-01/09; MUT-20 |
| CTL-02 Separation of duties | **implemented** | On-chain conflict check in `RWAToken`; requester/approver disjointness in the quorum; cross-contract audit | SOD-SC-01..05, F1; SIG-SC-06/22; GOV-SC-08; RA-PY-04/05; MUT-16 |
| CTL-06 Governance timelock | **implemented** | `TimelockController` holds every admin role; quorum is the only proposer/canceller; self-administered | GOV-SC-01..09; INV-04..06; E2E-P3-08; MUT-21 |
| CTL-07 Emergency pause | **implemented** | Independent pauser, immediate pause, governed unpause, runbook | PAU-SC-01..05; E2E-P3-07/08; MUT-19 |
| CTL-35 Upgrade safety | **implemented** | One UUPS contract; timelocked upgrades; locked initialisers; storage-layout check in CI | UPG-SC-01..09; UPG-LAYOUT-01..03; SL-PY-01..06; MUT-17/18 |
| CTL-41 Mandatory security events | partial | Every privileged function emits an attributable event, asserted per call; trail rebuilt from Anvil logs | RBAC-SC-01; SIG-SC-01; E2E-P3-10. Consumption by the Module 10 monitor is pending |
| CTL-37 Governed recovery (from Module 03) | **implemented** | Recovery execution now needs quorum + timelock | GOV-SC-07 |

## 8. Test Environment

| Item | Version / setting |
|---|---|
| Foundry / solc / EVM | v1.10.1 / 0.8.39 / osaka; OpenZeppelin v5.7.0; forge-std v1.18.0 |
| Fuzz / invariants (CI profile) | 1024 fuzz runs; invariants 256 runs x depth 32 (handler with governance-attack actions) |
| Python | 3.13, uv-locked; PyYAML 6.0.5 for the role matrix |
| Chain | Local Anvil, chain id 31337, timelock delay 2 days (clock advanced with `evm_increaseTime`) |
| Where run | Cloud sandbox (Linux x86_64), 2026-12-21. Lex's Windows machine: not yet ([how](../docs/RUNNING_TESTS.md)) |

Reproduce: `make test` (or `docker compose --profile tests run --rm --build tests` on Windows), `make e2e-phase3`,
`make storage-layout`, `make mutation`.

## 9. Security Test Cases

| Test ID | Security objective | Threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| RBAC-SC-01 | Every privileged function callable only by its holder | TM-001/018/021 | Governed deployment; 17 actors | 731 calls: holder succeeds and emits event; others refused with an authorisation error | As expected | [forge-test.txt](../docs/reports/phase-3-evidence/forge-test.txt) | Pass | Update `role-matrix.yaml` with every new function |
| RBAC-SC-02 | Deployer, auditor and outsiders hold nothing | TM-018 | - | No role on any contract | As expected | same | Pass | - |
| SOD-SC-01..05 | Conflicting roles cannot be combined; compatible ones can | TM-018 | Admin grants | `SeparationOfDuties__ConflictingRole` for each pair | As expected | same | Pass | - |
| SOD-SC-F1 | Conflict relation is symmetric and enforced for any pair | TM-018 | 1024 runs | No counter-example | None found | same | Pass | - |
| GOV-SC-01 | No EOA holds an admin role after deployment | TM-018 | - | Only timelock holds admin roles | As expected | same | Pass | - |
| GOV-SC-02 | Change executes only after the delay | TM-019 | Scheduled op | Refused before 2 days, executes after | As expected | same | Pass | - |
| GOV-SC-03 | Pending change can be cancelled | TM-019 | Scheduled op | Cancelled op cannot execute | As expected | same | Pass | - |
| GOV-SC-04 | Only the quorum schedules or cancels | TM-018 | Approver/issuer EOAs | `AccessControlUnauthorizedAccount` | As expected | same | Pass | - |
| GOV-SC-05 | The delay cannot be shortened without waiting the delay | TM-019 | - | `updateDelay` only via timelock itself | As expected | same | Pass | - |
| GOV-SC-06 | Reserve signer rotation is timelocked | TM-018 | - | Only after delay | As expected | same | Pass | - |
| GOV-SC-07 | Recovery needs compliance proposal, quorum and timelock | TM-018 | Recovery proposed | Executes only via timelock after both delays | As expected | same | Pass | - |
| GOV-SC-08 | Role grants are timelocked and SoD still applies | TM-001/018 | - | Timelock cannot grant itself MINTER | As expected | same | Pass | - |
| GOV-SC-09 | An operation runs once | TM-019 | Executed op | Second execute refused | As expected | same | Pass | - |
| PAU-SC-01 | Pauser pauses immediately | TM-020 | - | `Paused` event, same block | As expected | same | Pass | - |
| PAU-SC-02 | Pause blocks transfer, approved mint, burn, recovery | TM-020 | Paused | `EnforcedPause` on each | As expected | same | Pass | - |
| PAU-SC-03 | Pauser cannot unpause; governance can after delay | TM-020 | Paused | Unauthorised; unpause via quorum + timelock | As expected | same | Pass | - |
| PAU-SC-04/05 | Only pauser pauses; pauser replaceable by governance | TM-020 | - | As specified | As expected | same | Pass | - |
| UPG-SC-01/02 | Implementation initialiser locked; proxy initialises once | TM-019 | - | `InvalidInitialization` | As expected | same | Pass | - |
| UPG-SC-03 | Upgrade only by the timelock | TM-019 | - | Others refused | As expected | same | Pass | - |
| UPG-SC-04 | Governed upgrade to V2 preserves state | TM-019 | V2 appends a variable | `Upgraded`; state intact | As expected | same | Pass | - |
| UPG-SC-05 | Non-UUPS implementation refused | TM-019 | - | `ERC1967InvalidImplementation` | As expected | same | Pass | - |
| UPG-SC-06 | Terms only via timelock; notices by issuer | TM-018 | - | As specified | As expected | same | Pass | - |
| UPG-SC-07 | A V2 that inserts a variable corrupts state (why the layout check exists) | TM-019 | Bad V2 | `couponBps`/`maturity` read wrong values | As expected | same | Pass | Run the layout check before every upgrade |
| UPG-SC-08/09 | Initialise refuses non-lab chain; core contracts have no upgrade path | TM-019 | - | As specified | As expected | same | Pass | - |
| INV-04..06 | Random calls by any actor never change governance, signer or approvers, and no single actor succeeds at a privileged action | TM-018 | Handler, 256 x 32 | Invariants hold | Held | same | Pass | - |
| RM-PY-01..08 | Matrix is consistent with Solidity sources, the on-chain test and itself; no EOA admin | TM-018 | - | As specified | As expected | [pytest-repo.txt](../docs/reports/phase-3-evidence/pytest-repo.txt) | Pass | - |
| SL-PY-01..06 | Layout tool detects insertion, type change, removal; snapshot is V1 | TM-019 | - | As specified | As expected | same | Pass | - |
| RA-PY-01..06 | Role audit finds deployer admin, unexpected/missing holders, cross-contract conflicts | TM-018 | Synthetic holder sets | Findings as specified | As expected | [pytest-backend.txt](../docs/reports/phase-3-evidence/pytest-backend.txt) | Pass | - |
| UPG-LAYOUT-01..03 | Current layout matches snapshot; bad V2 is detected | TM-019 | `forge inspect` | Pass / detected | As expected | [storage-layout.txt](../docs/reports/phase-3-evidence/storage-layout.txt) | Pass | - |
| E2E-P3-01, 02, 07..10 | On Anvil: role audit clean; pause and governed unpause; deployer powerless; event trail | TM-018/020/021 | Local Anvil | As specified | 6/6 pass | [e2e-phase3.txt](../docs/reports/phase-3-evidence/e2e-phase3.txt) | Pass | - |
| MUT-16..21 | Removing each governance control fails the suite | All | Mutation script | Killed | 6/6 killed | [mutation-check.txt](../docs/reports/phase-3-evidence/mutation-check.txt) | Pass | - |

## 10. Expected Results

- No externally owned account holds an admin role; the deployer holds no role at all.
- Every privileged function is callable only by the role holder named in the matrix, and emits an event naming the
  actor.
- No account combines conflicting roles, on one contract or across contracts.
- Any configuration change, role change, upgrade or unpause needs 2-of-3 approval and a 2-day wait, and can be
  cancelled during the wait.
- Pause works immediately and only governance can undo it.
- An upgrade that would move existing storage is detected before deployment.

## 11. Actual Results

Executed on 2026-12-21 in the cloud sandbox. See [PROGRESS.md §3c](../PROGRESS.md) for the whole-project table.

| Suite | Result |
|---|---|
| Module 05 Solidity (role matrix 2, SoD 6, timelock 9, pause 5, upgrade 9, invariants 3) | **34 passed**, 0 failed |
| Module 05 Python (role matrix model 8, layout tool 6, role audit 6) | **20 passed**, 0 failed |
| Storage-layout check UPG-LAYOUT-01..03 | 3 of 3 pass |
| Anvil end-to-end E2E-P3-01, 02, 07..10 | 6 passed (whole run 10/10) |
| Mutation check MUT-16..21 | 6 of 6 killed |
| SMTChecker (CHC), 20 s per query | **No counterexample** on ApprovalQuorum or RWAToken; 13 and 35 items left unproved (loop counters, array indexing, much of it in inherited OpenZeppelin code) - see [smtchecker.txt](../docs/reports/phase-3-evidence/smtchecker.txt). Unproved is not proved safe; fuzzing, invariants and mutation testing carry the assurance |

Findings during development (real, not staged):

1. **Separation of duties broke the Phase 2 deployment.** The Phase 2 script gave the same account `MINTER_ROLE`
   and `BURNER_ROLE`; with SoD enabled that deployment reverted. It now uses a separate burner account. This is
   the control doing its job on our own code.
2. **Event assertions can pass for the wrong reason.** In UPG-SC-04/06 the first `vm.expectEmit` matched the
   timelock's own `CallSalt` event during scheduling instead of the target's event at execution. The tests now
   schedule, wait, then arm `expectEmit` immediately before `execute`, so they check the event the change emits.
3. **A bad upgrade is silent.** UPG-SC-07 shows a V2 that inserts one variable upgrades successfully and then
   reports a wrong coupon and maturity. Nothing reverts; only the layout check catches it.

## 12. Residual Risks

- **Two colluding approvers** can schedule any change. The delay gives two days to notice and cancel, but nothing
  watches the timelock yet (Module 10, CTL-29). TM-018 stays above its target until monitoring exists.
- **Cross-contract SoD is detective, not preventive.** One contract cannot see roles on another; the role audit
  must run after every role change (scheduled run pending, Module 10).
- **Pause is all-or-nothing.** There is no partial pause (e.g. redemptions only); a long pause blocks investors.
- **Liveness.** If two approvers are lost, nothing can be changed, including approver replacement. A documented
  break-glass process is a business decision the lab does not simulate.
- **Per-identity holding limit** (carried from Phase 2) is still pending.
- **Upgradeability is limited, not removed.** `ProgrammeConfig` can still be replaced by governance with any code;
  review of the new implementation is a process control.

## 13. Financial Institution Implications

- Map smart-contract roles to the bank's existing entitlement model and recertify them like any other privileged
  access. The role matrix in this module is the artefact an auditor will ask for.
- A **timelock is a change-management window** for code: it only reduces risk if someone reviews the pending change
  and has the authority to cancel it.
- Keep the emergency stop independent of governance and rehearse it; the runbook matters as much as the function.
- Prefer non-upgradeable core contracts. Where upgrades are needed, treat each one as a production change with
  layout checks, review and notice.

## 14. References

- OpenZeppelin Contracts v5.7.0 (`AccessControl`, `TimelockController`, `Pausable`, `UUPSUpgradeable`, `ERC1967Proxy`)
- ERC-1967 (proxy storage slots), ERC-1822 (UUPS); OWASP SCSVS (AUTH, GOV, ARCH); ISO/IEC 27001:2022 Annex A 5.3,
  5.15, 8.2, 8.32; NIST CSF 2.0 PR.AA, PR.PS, GV.RR
- Lab: [ADR-0011](../docs/architecture/adr/ADR-0011-timelock-governance-and-role-model.md),
  [ADR-0012](../docs/architecture/adr/ADR-0012-minimal-upgradeability.md), [Module 04](../04-signature-security/README.md),
  [pause runbook](runbooks/emergency-pause.md), [running the tests](../docs/RUNNING_TESTS.md)

## 15. LinkedIn Article Draft

See [docs/articles/05-access-control.md](../docs/articles/05-access-control.md) (300-500 words, length checked by
REPO-11).

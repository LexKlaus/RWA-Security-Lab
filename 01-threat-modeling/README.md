# Module 01 - RWA Threat Modeling

| | |
|---|---|
| Status | Implemented and validated in Phase 1 (2026-12-15) |
| Directory | `01-threat-modeling/` |
| Deliverables | System architecture diagram, data flow diagram, threat model, asset inventory, trust boundary analysis, risk register, security control matrix |
| Run | `make threat-model` (validate + regenerate) and `uv run pytest 01-threat-modeling/tests` |

## 1. Executive Summary

The simulated tokenized-bond platform was decomposed into 34 components, 9 trust zones, 11 trust boundaries and
20 data flows. STRIDE analysis produced **47 threats** against **17 assets**, rated on a 5x5 scale across four
impact dimensions (confidentiality, integrity, availability and **ownership-record integrity**). Two risks are
Critical (a single administrator holding all roles; leaked secrets), 39 High and 6 Medium. They map to **42
controls** and **38 security requirements** that drive Modules 02-10.

The model is code: YAML validated by a JSON Schema and ten consistency rules, with the risk register, control
matrix, security requirements, threat catalogue and data-flow diagram generated from it. **29 automated tests
were executed and passed.** During development the validator caught 26 schema errors and then 12 real modelling
gaps, which were fixed (see §11). Only one control (CTL-33, the local-only environment guard) is implemented with
evidence; **current residual risk equals inherent risk** for all other threats.

## 2. Business Context

Example Issuer Bank (fictional) issues tokens representing claims on fictional government bonds held by
Example Custody Trust (fictional). Supervisors, auditors and boards of a real institution would ask: *what can go
wrong, how bad is it, what controls exist and how do we know they work?* Threat modeling is how that question is
answered before code is written, and the risk register is how it is tracked afterwards.

Key stakeholders (full list in [asset-inventory.md](generated/asset-inventory.md#stakeholders)): issuer, custodian,
investors, compliance officer, oracle operator, governance administrator, auditor, regulator (simulated),
security operations, platform engineering.

## 3. Technical Background

- **STRIDE** classifies threats as Spoofing, Tampering, Repudiation, Information disclosure, Denial of service and
  Elevation of privilege. It is applied per component and per data flow that crosses a trust boundary.
- **Trust boundary**: a place where data or control passes between parties with different levels of trust. In RWA
  systems two boundaries are unusual: the *reserve attestation* path (custodian -> chain) and the
  *legal-technical* boundary (legal register <-> token ledger).
- **Risk rating**: likelihood x impact, each 1-5 (methodology: [methodology.md](../docs/risk-assessments/methodology.md)).
- **Threat model as code** (ADR-0006): the model is data, so completeness and traceability can be tested like code.

## 4. System Architecture

The system architecture, trust zones, privileged-role model and key sequences are in
[ARCHITECTURE.md](../ARCHITECTURE.md) (9 Mermaid diagrams). The data flow diagram below is **generated** from
[`model/system.yaml`](model/system.yaml), so it cannot drift from the threat model:
[data-flow-diagram.md](generated/data-flow-diagram.md).

| Artefact | File |
|---|---|
| Components, zones, boundaries, flows, assumptions | [model/system.yaml](model/system.yaml) |
| Assets | [model/assets.yaml](model/assets.yaml) |
| Threats | [model/threats.yaml](model/threats.yaml) |
| Controls (with indicative framework mapping) | [model/controls.yaml](model/controls.yaml) |
| Security requirements | [model/requirements.yaml](model/requirements.yaml) |
| Schema | [schema/threat-model.schema.json](schema/threat-model.schema.json) |
| Validator and generators | [tmtool/](tmtool/) |

## 5. Security Threats

47 threats; distribution by STRIDE: Tampering 15, Spoofing 8, Elevation of Privilege 8, Denial of Service 6,
Repudiation 5, Information Disclosure 5. Full catalogue: [threat-catalogue.md](generated/threat-catalogue.md);
per-component view: [stride-matrix.md](generated/stride-matrix.md); per boundary:
[trust-boundary-analysis.md](generated/trust-boundary-analysis.md).

Top risks (inherent score): TM-018 single administrator holds all roles (20), TM-038 secrets committed or leaked (20),
TM-004 stale reserve attestation (16), TM-007 transfer to ineligible investor (16), TM-012 forged KYC webhook (16),
TM-022 stale NAV (16), TM-034 broken object-level authorisation (16), TM-036 session hijacking (16), TM-041
undetected suspicious activity (16). Ranked list: [risk register](../docs/risk-assessments/risk-register.md).

RWA-specific threats worth highlighting: TM-006 overstated proof-of-reserve assurance, TM-044 divergence between
token ledger and legal register, TM-045 lost investor wallet stranding entitlement.

## 6. Security Assumptions

| ID | Assumption |
|---|---|
| AS-01 | All assets, identities, prices and transactions are fictional and generated inside the lab. |
| AS-02 | Local Anvil chains have instant finality and no adversarial validators; reorg and MEV risks are modelled, not reproduced. |
| AS-03 | The token represents a claim recorded by the issuer; legal ownership is determined off-chain (TB-10). The lab makes no legal claim. |
| AS-04 | HSM and MPC key custody are simulated in software unless a genuine integration is explicitly documented. |
| AS-05 | The custodian is honest but fallible; deliberate custodian fraud is in scope only as far as reconciliation can detect it. |
| AS-06 | OpenZeppelin Contracts, Foundry and solc behave as documented; their own flaws are supply-chain risk (TM-040). |
| AS-07 | Investors self-custody wallets; wallet compromise is outside platform control but its consequences are in scope. |
| AS-08 | Security testing targets only the lab's local environment with synthetic accounts. |
| AS-09 | Ratings are ordinal expert judgements for prioritisation, not calibrated loss estimates. |

## 7. Security Controls

42 controls (31 preventive, 7 detective, 4 corrective) with verification method, owning
module, requirement links and indicative mapping to ISO/IEC 27001:2022 Annex A, NIST CSF 2.0, OWASP ASVS 5.0,
OWASP API Top 10 (2023) and OWASP SCSVS: [security control matrix](../docs/control-matrix/security-control-matrix.md).
Mapping is for learning and gap analysis only and does **not** imply compliance or certification.

Controls owned by this module:

| Control | Status | Evidence |
|---|---|---|
| CTL-33 Local-only environment guard | Implemented | ENV-SC-01..05, ENV-BE-01..13, ENV-E2E-01..05 (§11) |
| Threat-model validator (rules V-01..V-10) | Implemented (process control supporting CTL-31) | TM-T-01..20 (§11) |

## 8. Test Environment

| Item | Value |
|---|---|
| OS | Linux x86_64 (cloud sandbox), 4 vCPU |
| Python / uv | 3.13.18 / 0.11.32; PyYAML 6.0.5, jsonschema 4.26.0, pytest 9.2.0 (from `uv.lock`) |
| Foundry / solc | 1.10.1 / 0.8.39 (for the CTL-33 contract tests) |
| Docker / Compose | 29.9.3 / v5.7.1 (for ENV-E2E tests) |
| Mermaid check | mermaid 11.17.2 + jsdom 26.1.0 (`tools/mermaid-check`) |
| Data | Model files in `model/`; no external data |

## 9. Security Test Cases

Validator rules (each is also exercised by a negative test that injects the fault):

| Rule | Check |
|---|---|
| V-01 | Schema: required fields, enums (STRIDE, ratings 1-5), ID formats, framework ids are strings |
| V-02 | IDs unique within and across collections |
| V-03 | Every reference (component, flow, boundary, asset, control, requirement, zone, owner) resolves |
| V-04 | All six STRIDE categories present |
| V-05 | Every trust boundary and data flow has threats; every Critical/High asset is threatened |
| V-06 | Target residual never exceeds inherent likelihood or impact |
| V-07 | Every High/Critical risk has a preventive **and** a detective/corrective control |
| V-08 | No orphan controls; every requirement implemented by at least one control |
| V-09 | Controls marked implemented/partial carry evidence |
| V-10 | Every lab module 01-10 owns at least one threat or control |

| Test ID | Security objective | Associated threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| TM-T-01 | Model is complete and consistent | All | Model files present | 0 validation errors | 0 errors | [pytest log](evidence/pytest-module01.txt) | Pass | - |
| TM-T-02 | STRIDE coverage | All | - | All 6 categories present | All 6 present | same | Pass | - |
| TM-T-03 | Boundary and flow coverage | All TB/DF | - | Every TB-xx and DF-xx has threats | 11/11, 20/20 | same | Pass | - |
| TM-T-04 | Correct risk banding (9 cases) | - | - | Scores map to documented bands | As expected | same | Pass | - |
| TM-T-05 | Register completeness | - | - | One CSV row per threat | 47 rows | same | Pass | - |
| TM-T-06 | No drift between model and generated docs | Stale documentation | Docs generated | Committed docs equal fresh render | Equal | same | Pass | Run `make threat-model` if it fails |
| TM-T-07 | Detect dangling control reference | Untraceable risk treatment | Inject CTL-99 | V-03 raised | V-03 raised | same | Pass | - |
| TM-T-08 | Reject invalid STRIDE category | Mis-classified threats | Inject "Phishing" | V-01 raised | V-01 raised | same | Pass | - |
| TM-T-09 | Detect residual > inherent | Over-optimistic ratings | Inject 5x5 residual on 2x2 threat | V-06 raised | V-06 raised | same | Pass | - |
| TM-T-10 | Detect missing detective control | Single-layer defence | TM-001 with preventive only | V-07 raised | V-07 raised | same | Pass | - |
| TM-T-11 | Detect orphan control | Unjustified controls | Add unused CTL-98 | V-08 raised | V-08 raised | same | Pass | - |
| TM-T-12 | Prevent overstated control status | False assurance | Mark CTL-01 implemented without evidence | V-09 raised | V-09 raised | same | Pass | - |
| TM-T-13 | Detect uncovered trust boundary | Blind spot | Remove TB-09 threats | V-05 raised for TB-09 | Raised | same | Pass | - |
| TM-T-14 | Reject numeric framework ids (YAML 8.20 -> 8.2) | Wrong compliance mapping | Inject floats | V-01 raised | V-01 raised | same | Pass | - |
| TM-T-15 | Detect duplicate ids | Ambiguous traceability | Duplicate TM-001 | V-02 raised | V-02 raised | same | Pass | - |
| TM-T-16 | DFD covers every flow and boundary | Diagram drift | - | All DF/TB ids in Mermaid | All present | same | Pass | - |
| TM-T-17 | Hand-written docs reference every TB (2 docs) | Doc drift | - | ARCHITECTURE.md and THREAT_MODEL.md contain TB-01..11 | Both complete | same | Pass | - |
| TM-T-18 | Only fictional identifiers | Real data in lab | - | No ISIN-shaped ids, e-mails, 32-byte hex | None found | same | Pass | - |
| TM-T-19 | No overstated control status in Phase 1 | False assurance | - | Only CTL-33 implemented; register states current = inherent | As expected | same | Pass | - |
| TM-T-20 | Narrative numbers match the model | Doc drift | - | THREAT_MODEL.md counts equal model counts | Equal | same | Pass | - |
| DOC-MM-01 | All Mermaid diagrams parse | Broken architecture docs | Node.js | 0 parse failures | 11 parsed, 0 failed (after fixing 1 error) | [mermaid-check.txt](../docs/reports/phase-1-evidence/mermaid-check.txt) | Pass | - |
| ENV-SC-01..05 | Contracts deploy only on lab chains (CTL-33) | TM-043 | Foundry 1.10.1 | Deploy on 31337/31338; revert elsewhere (fuzzed, 1024 runs) | 5/5 pass | [forge-test.txt](../docs/reports/phase-1-evidence/forge-test.txt) | Pass | - |
| ENV-BE-01..13 | Backend refuses non-local configuration; no error leakage | TM-043, TM-038 | Python 3.13 | Non-local RPC/DB/chain id rejected; secret not in repr | 18/18 pass | [pytest-backend.txt](../docs/reports/phase-1-evidence/pytest-backend.txt) | Pass | - |
| ENV-E2E-01..05 | Running stack is local-only and functional | TM-043 | `docker compose up` | Chain id 31337, loopback ports, ready API, deploy works | 5/5 pass | [env-smoke-test.txt](../docs/reports/phase-1-evidence/env-smoke-test.txt) | Pass | - |

## 10. Expected Results

- The committed model validates with zero errors and only informational W-01 warnings (11 components that are
  threatened indirectly, e.g. dashboards and external feeds).
- Every negative test (TM-T-07..15) triggers exactly the rule it targets.
- Generated documents are byte-identical to a fresh render.
- The environment refuses any non-lab chain, RPC or database configuration.

## 11. Actual Results

Executed on 2026-12-15 in the Phase 1 environment (§8). Raw outputs are stored in [`evidence/`](evidence/) and
[`docs/reports/phase-1-evidence/`](../docs/reports/phase-1-evidence/).

| Suite | Result |
|---|---|
| Module 01 tests (`pytest 01-threat-modeling/tests`) | **29 passed**, 0 failed |
| `python -m tmtool check` | Model valid: 47 threats, 42 controls, 38 requirements, 11 trust boundaries; generated documents up to date; 11 W-01 warnings |
| Mermaid syntax check | 11 diagrams parsed, 0 failed |
| CTL-33 evidence | forge 5/5, backend pytest 18/18, environment smoke 5/5 |

Findings made by the controls during development (these are real outcomes, not staged):

1. **First validation run: 26 schema errors.** Unquoted commas inside YAML flow mappings had silently split
   descriptions into extra keys. The schema's `additionalProperties: false` caught every case.
2. **ISO mapping corruption.** YAML parsed ISO/IEC 27001 control `8.20` as the float `8.2` (a different control).
   Fixed by quoting and by making the schema require strings (regression test TM-T-14).
3. **Second run: 12 rule violations.** One data flow (DF-02, KYC submission) had no threat; 11 High/Critical
   risks lacked either a preventive or a detective/corrective control. Fixes added threats TM-046 and TM-047 and
   controls CTL-39 (atomic DvP), CTL-40 (append-only audit storage), CTL-41 (mandatory contract security events)
   and CTL-42 (register of record).
4. **Mermaid parse error** in the issuance sequence diagram (a `;` is a statement separator); fixed.
5. **Article accuracy check.** The draft LinkedIn opening claimed most threats were outside contracts; querying
   the model showed 21/47 target contracts directly, so the claim was corrected.

## 12. Residual Risks

- **All 47 threats currently keep their inherent rating.** Even TM-043, which CTL-33 addresses, also relies on
  CTL-27 and CTL-31, which are only partial. Target residual ratings in the register are goals.
- Ratings are subjective (AS-09); a second reviewer has not yet challenged them.
- The validator checks structure and traceability, not whether a threat list is *complete*. Completeness still
  depends on analyst judgement and periodic review.
- OWASP Threat Dragon export is not yet produced (planned); the model is currently only in YAML/Markdown/Mermaid.
- Framework mappings are indicative and chapter-level for ASVS; SCSVS category identifiers should be re-checked
  against the current OWASP release in Module 10.

## 13. Financial Institution Implications

- **Board and risk committee:** the register shows that the largest RWA risks are governance and key management
  (TM-018, TM-001, TM-016) and data provenance (reserves, NAV, KYC), not exotic contract bugs.
- **Second and third line:** a machine-readable model gives auditors traceability from threat to requirement to
  control to test evidence, and makes "control implemented" a verifiable statement rather than an assertion.
- **Legal and operations:** the legal-technical boundary (TB-10) needs an explicit register-of-record decision and
  reconciliation process before launch; technology cannot resolve it alone.
- **Vendor management:** custodians, KYC providers, oracle operators and RPC providers sit on trust boundaries and
  should be assessed as part of the tokenization programme, not separately.

## 14. References

STRIDE (Microsoft Threat Modeling Tool documentation); ISO/IEC 27005:2022; ISO/IEC 27001:2022 Annex A; NIST CSF 2.0;
OWASP ASVS 5.0; OWASP API Security Top 10 (2023); OWASP SCSVS; ERC-3643, ERC-4626, ERC-7540, EIP-712. Links:
[docs/references](../docs/references/README.md).

## 15. LinkedIn Article Draft

[docs/articles/01-threat-modeling.md](../docs/articles/01-threat-modeling.md) (body length checked by REPO-11).

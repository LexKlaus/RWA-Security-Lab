# Threat Model - RWA Security Lab

> Phase 5 update, model version 0.5.0 (2026-12-29). Simulated platform; all parties and assets are fictional.
> The threat model is **machine-readable** and validated by automated tests. This document is the narrative
> summary; the authoritative data is in [`01-threat-modeling/model/`](01-threat-modeling/model/).

## 1. Scope and method

| Item | Value |
|---|---|
| System | Simulated tokenized government bond platform (see [ARCHITECTURE.md](ARCHITECTURE.md)) |
| In scope | Off-chain services, smart contracts, portals, local chains, signer, external data feeds (simulated), legal-technical boundary, software supply chain |
| Out of scope | Real custodians/KYC vendors, public blockchains, real bridges, physical security, investor endpoint security beyond its consequences |
| Method | STRIDE per element and per data flow across 11 trust boundaries, then 5x5 likelihood x impact rating |
| Impact dimensions | Confidentiality, Integrity, Availability, and **Ownership-record integrity** (whether the system's view of who owns what stays correct) |
| Tooling | `tmtool` validator and generators (Module 01); diagrams in Mermaid; Threat Dragon export planned (see PROGRESS.md) |

## 2. Results at a glance

| Metric | Value |
|---|---|
| Components / trust boundaries / data flows | 34 / 11 / 20 |
| Assets | 17 (5 Critical, 12 High) |
| Threats | 47 (Tampering 15, Spoofing 8, Elevation of Privilege 8, Denial of Service 6, Repudiation 5, Information Disclosure 5) |
| Inherent ratings | Critical 2, High 39, Medium 6, Low 0 |
| Controls | 42 (31 implemented, 9 partial, 2 planned) |
| Security requirements | 38 (SR-01..SR-38) |

**Current residual risk equals inherent risk for 40 of 47 threats.** Phase 2 verified six controls
(CTL-08..CTL-13: identity registry, transfer compliance, no on-chain PII, reserve-gated issuance, signed fresh
attestations, independent reconciliation). Phase 3 verified nine more (CTL-01..CTL-07, CTL-35, CTL-37: least
privilege, separation of duties, M-of-N approval, EIP-712 replay protection, content verification, governance
timelock, emergency pause, upgrade safety, governed recovery). Phase 4 verified eight more (CTL-14..CTL-20,
CTL-39: oracle freshness, bounds, circuit breaker and decimal normalisation; NAV safe state; redemption state
machine; liquidity caps; accounting invariants; bridge message authentication and replay protection; cross-chain
supply reconciliation; hash-time-locked DvP). Phase 5 verified seven more (CTL-21..CTL-26, CTL-34: sessions with
simulated MFA, object, function and tenant authorisation, input validation, rate limits, webhook signatures,
personal-data protection, and the simulation notice in the portal). CTL-28 and CTL-40 (audit log) moved to partial:
the hash chain and the restricted database role exist, external anchoring does not. Seven threats now have every
listed control implemented, so their current residual moves to the target: TM-005 (double-counted reserve records),
TM-006 (overstated proof-of-reserve assurance), TM-024 (decimal or unit mismatch), TM-027 (vault share-price
manipulation), TM-030 (replayed cross-chain message), TM-031 (forged cross-chain message) and TM-037 (API resource
exhaustion). The other API threats (TM-012, TM-034..TM-036, TM-046, TM-047) have their preventive controls in place,
but each also lists security monitoring (CTL-29) or the audit log (CTL-28), which Module 10 completes; the register
names the verified controls per risk.
The *target residual* is a design goal, not an achievement.

## 3. Highest inherent risks

| Rank | Threat | Score | Why it matters to a financial institution | Planned controls |
|---|---|---|---|---|
| 1 | TM-018 Single administrator holds all roles | 20 Critical | One compromised admin key = unbacked issuance, removed compliance, frozen redemptions | CTL-01, CTL-02, CTL-06, CTL-29 |
| 2 | TM-038 Secrets committed or leaked | 20 Critical | Most common real-world root cause of key compromise | CTL-27, CTL-26, CTL-31 |
| 3 | TM-004 Stale reserve attestation accepted | 16 High | Issuance continues after reserves fall | CTL-12, CTL-11, CTL-29 |
| 4 | TM-007 Transfer to ineligible investor | 16 High | Regulatory breach; ownership by non-permitted persons | CTL-09, CTL-08, CTL-29 |
| 5 | TM-012 Forged KYC webhook | 16 High | Eligibility granted without verification | CTL-25, CTL-23, CTL-28 |
| 6 | TM-022 Stale NAV used for pricing | 16 High | Investors redeem at wrong prices; fairness and conduct risk | CTL-14, CTL-15, CTL-29 |
| 7 | TM-034 Broken object-level authorisation | 16 High | KYC data of other investors exposed (privacy breach) | CTL-22, CTL-26, CTL-28 |
| 8 | TM-036 Session hijacking / credential stuffing | 16 High | Account takeover of investors or staff | CTL-21, CTL-24, CTL-29 |
| 9 | TM-041 Undetected suspicious on-chain activity | 16 High | Incidents found late; losses grow | CTL-29, CTL-30, CTL-28, CTL-41 |
| 10 | TM-001 Minter key compromise | 15 High | Direct dilution of all holders | CTL-36, CTL-03, CTL-11, CTL-29, CTL-07, CTL-41 |

Full list, ordered by score: [risk register](docs/risk-assessments/risk-register.md)
([CSV](docs/risk-assessments/risk-register.csv)). Catalogue grouped by STRIDE:
[threat catalogue](01-threat-modeling/generated/threat-catalogue.md).

## 4. Threats by trust boundary

| Boundary | Representative threats |
|---|---|
| TB-01 Public clients -> API | TM-034 BOLA, TM-036 session hijacking, TM-037 resource exhaustion, TM-046 KYC over-collection |
| TB-02 Staff consoles -> API | TM-035 investor reaches admin functions, TM-014 blind signing, TM-015 quorum bypass |
| TB-03 API -> services/DB | TM-039 audit log tampering, TM-047 SQL injection / over-privileged DB role |
| TB-04 Off-chain -> chain | TM-002 unbacked issuance, TM-022 stale NAV, TM-042 wrong RPC data |
| TB-05 Key custody | TM-013 signature replay, TM-016 key extraction, TM-017 signer as oracle |
| TB-06 External providers | TM-003 forged custodian statement, TM-012 forged KYC webhook, TM-023 bad price |
| TB-07 Untrusted callers -> contracts | TM-007 ineligible receiver, TM-026 double settlement, TM-027 vault share manipulation |
| TB-08 Privileged roles | TM-001 minter compromise, TM-018 single admin, TM-019 malicious upgrade, TM-020 pause abuse |
| TB-09 Chain A <-> chain B | TM-030 replay, TM-031 forged message, TM-032 pre-finality action, TM-033 partial DvP |
| TB-10 Legal <-> on-chain | TM-006 overstated proof-of-reserve assurance, TM-044 ledger/register divergence, TM-045 lost wallet |
| TB-11 Supply chain | TM-038 leaked secrets, TM-040 compromised dependency, TM-043 lab code used on a public network |

Detailed analysis: [trust-boundary-analysis.md](01-threat-modeling/generated/trust-boundary-analysis.md).

## 5. Security assumptions

AS-01..AS-09 are listed in [`system.yaml`](01-threat-modeling/model/system.yaml) and in the
[Module 01 README](01-threat-modeling/README.md#6-security-assumptions). The most consequential are:

- **AS-02** Local chains have instant finality and honest validators; reorg and MEV risks are modelled, not reproduced.
- **AS-03** Tokens represent claims recorded by the issuer; legal ownership is determined off-chain.
- **AS-04** HSM and MPC custody are *simulated* in software.
- **AS-05** The custodian is honest but fallible; deliberate custodian fraud is in scope only as far as reconciliation can detect it.

## 6. Limitations of this threat model

- Ratings are expert judgement on an ordinal scale (AS-09); they rank priorities, they do not estimate losses.
- The model reflects the *designed* system. It must be revisited as each module is implemented (ROADMAP gate).
- Threats against real third parties (custodian banks, KYC vendors, RPC providers) are represented only by their
  effects at the trust boundaries.
- Economic and market-structure risks (e.g. bond default, interest-rate risk) are out of scope except where they
  surface as valuation or liquidity security events.

## 7. Maintenance

Edit the YAML, then run `make threat-model` (validate + regenerate). CI runs `python -m tmtool check`, which fails
if any generated document is stale or any consistency rule (V-01..V-10) is violated.

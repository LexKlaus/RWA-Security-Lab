# Risk Assessment Methodology

Approach inspired by ISO/IEC 27005 (risk identification, analysis, evaluation, treatment). The lab uses it for
prioritisation and teaching; it is not a certified risk assessment.

## 1. Identification

Threats are identified with STRIDE for every component and data flow that crosses a trust boundary
(`01-threat-modeling/model/`). Each threat names the assets it affects and the boundary it crosses.

## 2. Analysis - 5x5 scale

**Likelihood** (for this simulated platform, assuming a motivated external attacker or an error-prone insider)

| Score | Label | Guide |
|---|---|---|
| 1 | Rare | Requires several independent failures or nation-state capability |
| 2 | Unlikely | Requires insider access or a non-trivial chain of weaknesses |
| 3 | Possible | Known attack pattern; plausible without the planned control |
| 4 | Likely | Common in comparable systems or incidents; easy to trigger by mistake |
| 5 | Almost certain | Trivially exploitable or already observed |

**Impact** - the highest of the four dimensions

| Score | Label | Confidentiality | Integrity | Availability | Ownership records |
|---|---|---|---|---|---|
| 1 | Negligible | Non-sensitive internal data | Cosmetic | Minutes | None |
| 2 | Minor | Limited internal data | Correctable data errors | Hours | Single record, self-correcting |
| 3 | Moderate | Single investor's personal data | Wrong price/state for some users | A day | Few records need manual correction |
| 4 | Major | Many investors' personal data | Unauthorised state change with financial effect | Days; redemptions blocked | Many records wrong; legal reconciliation needed |
| 5 | Severe | Keys or full KYC dataset | Unbacked supply or loss of funds | Programme halted | Ledger can no longer be trusted as a representation |

**Score** = likelihood x impact. **Bands:** Critical 20-25, High 10-19, Medium 5-9, Low 1-4.
Within a band, risks are ordered by score. The High band is wide by design; Phase 2+ treatment order follows the
register order.

## 3. Evaluation and treatment

| Rating | Treatment rule |
|---|---|
| Critical | Must be reduced before the related module is accepted; preventive **and** detective/corrective controls required |
| High | Must be reduced; preventive and detective/corrective controls required (enforced by rule V-07) |
| Medium | Reduce where cost-effective, otherwise accept with documented rationale |
| Low | Accept and monitor |

## 4. Inherent, target residual and current residual

- **Inherent** - before any lab control.
- **Target residual** - expected rating once the listed controls are implemented **and verified**.
- **Current residual** - what is true today. It equals inherent unless every listed control has status
  `implemented` with evidence. In Phase 1 that is the case only for the environment guard.

## 5. Review

The register is regenerated from the model on every change (`make threat-model`) and reviewed at each phase gate.

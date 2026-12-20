# Module 02 scenarios

Scenarios are code, so tests and the generated report share one definition:
[`backend/app/tools/por_scenarios.py`](../../backend/app/tools/por_scenarios.py). Data comes from the fictional
seed in [`backend/app/data/fictional_bonds.json`](../../backend/app/data/fictional_bonds.json): six simulated bonds
(one matured, one not programme-eligible), five booked custody positions, reference prices.

| Id | Who misbehaves | What happens | Threat | Expected exception codes |
|---|---|---|---|---|
| S02-01 | Nobody | Honest statement, honest attestation, supply at 50% of reserves | - | none |
| S02-02 | Custodian (careless) | A booked position is missing from the statement | TM-002 | MISSING_POSITION |
| S02-03 | Custodian (careless or dishonest) | A position is reported twice | TM-005 | DUPLICATE_POSITION |
| S02-04 | Anyone in transit | A line is altered after the custodian signed | TM-003 | QUANTITY_MISMATCH, ATTESTATION_ROOT_MISMATCH, VALUATION_OUT_OF_TOLERANCE |
| S02-05 | Relayer / operator | A statement older than 24 h is presented | TM-004 | STALE_STATEMENT, ATTESTATION_REJECTED |
| S02-06 | Custodian (dishonest) | An eligible bond is swapped for a matured one, old total signed | TM-002 | POSITION_DETAIL_MISMATCH, INELIGIBLE_ASSET, ATTESTATION_VALUE_OVERSTATED |
| S02-07 | Custodian (dishonest, consistent) | Every price inflated 10%, total matches the inflated lines | TM-006 | VALUATION_OUT_OF_TOLERANCE |
| S02-08 | Custodian | Unknown asset in an unbooked account | TM-003 | UNEXPECTED_POSITION, UNKNOWN_ASSET |
| S02-09 | Attacker | Attestation signed with a non-custodian key | TM-003 | ATTESTATION_REJECTED |
| S02-10 | Relayer | Previously accepted attestation replayed | TM-004 | ATTESTATION_REJECTED |
| S02-11 | Issuer operations | Supply 1 unit above recomputed reserves | TM-002 | RESERVE_SHORTFALL |
| S02-12 | Custodian (dishonest) | Signs a total twice what its own lines support | TM-006 | ATTESTATION_VALUE_OVERSTATED |

Run `make por-report` to regenerate [`../evidence/reconciliation-scenarios.md`](../evidence/reconciliation-scenarios.md);
test POR-PY-31 fails if the committed report differs from a fresh run.

On-chain counterparts (Foundry): tampering, wrong signer, replay, rollback, staleness and supply-cap attacks are in
[`contracts/test/reserves/`](../../contracts/test/reserves/) and [`contracts/test/token/`](../../contracts/test/token/).

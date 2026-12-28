# Runbook - Emergency pause of the lab token (CTL-07)

Simulation runbook for the fictional programme. Roles refer to [role-matrix.yaml](../role-matrix.yaml).

## When to pause

Pause first, investigate second, when any of these is suspected: unauthorised mint or burn; compromise of a
privileged key (approver, issuer, burner, compliance, custodian); a reserve shortfall flagged by reconciliation;
an unexpected `RoleGranted`, `Upgraded`, `CustodianSignerChanged` or `CallScheduled` event; a compliance order.

## Steps

| # | Who | Action | Evidence to keep |
|---|---|---|---|
| 1 | Pauser (security operations) | `RWAToken.pause()` from the pauser key. Takes effect in the next block; no approval needed | Tx hash, `Paused(pauser)` event |
| 2 | Pauser | Notify issuer, compliance and the governance approvers through the out-of-band channel | Time of notice |
| 3 | Governance approvers | If a timelocked operation is suspicious, cancel it: the quorum calls `TimelockController.cancel(id)` (2 of 3 approvals) | `Cancelled(id)` event |
| 4 | Governance approvers | If a key is compromised: revoke or replace it through the quorum and timelock (for example `revokeRole`, `removeApprover`, `setCustodianSigner`) | `CallScheduled`/`CallExecuted`, role events |
| 5 | Compliance | Freeze affected wallets (`setFrozen`) and, if needed, propose recoveries | `WalletFrozen`, `RecoveryProposed` |
| 6 | Issuer + reconciliation | Reconcile supply, holders and reserves against the register of record (Module 02) | Reconciliation report |
| 7 | Governance approvers | Decide to resume; the quorum schedules `RWAToken.unpause()`; anyone executes it after the 2-day delay | `CallScheduled`, `Unpaused`, decision record |

## What pause does and does not stop

Stops every balance change: transfers, approved mints, redemption burns and recovery transfers (PAU-SC-02). It
does not stop governance: scheduling, cancelling, role changes and signer rotation still work, so the fix can be
prepared while paused. Attestations can still be submitted. The pauser cannot unpause (PAU-SC-03), so a stolen
pauser key can halt the token (denial of service) but cannot move value; governance replaces it (PAU-SC-05).

## Known trade-off

Unpausing takes at least the timelock delay (2 days in the lab). A real programme would set this with treasury and
operations, and might use a separate, shorter timelock for unpause only. Recorded as a residual risk in the
[Module 05 README](../README.md#12-residual-risks).

# ADR-0011 Timelocked governance and the lab role model

- Status: Accepted (2026-12-21, Phase 3)

**Context.** Phase 2 left an EOA administrator on every contract and carried forward "timelock and M-of-N for
recovery, signer rotation and the freshness window". SR-05/06/10/11 need least privilege, separation of duties,
timelocked configuration and an independent pauser.

**Decision.**

- One OpenZeppelin `TimelockController` (2-day minimum delay in the lab), self-administered, with `ApprovalQuorum`
  as the only proposer and canceller and an open executor role (anyone may execute a READY operation; its content
  was fixed at scheduling).
- The timelock holds `DEFAULT_ADMIN_ROLE` on every contract and every configuration role: reserve admin (signer
  rotation, freshness window), asset manager, trusted-issuer admin, recovery agent, programme terms and upgrades.
- Operational roles that must act immediately stay with separate keys: pauser, burner, compliance officer,
  registrar. The quorum holds MINTER_ROLE (issuance needs a request plus M approvals, no delay).
- The deployer renounces every role at the end of deployment (`script/GovernedDeployment.sol`).
- Separation of duties is enforced on-chain inside a contract (`SeparationOfDuties`) and across contracts by an
  off-chain role audit against `05-access-control/role-matrix.yaml`.

**Consequences.** No single key can change configuration, roles or code, and every change is visible for two days
before it takes effect. Costs: unpause and urgent fixes also wait for the delay (runbook trade-off); a single
timelock is a single queue (no per-action delays). The Phase 2 deployment script (`DeployPhase2.s.sol`) keeps an
EOA admin for the Module 02/03 walkthrough and is documented as non-governed.

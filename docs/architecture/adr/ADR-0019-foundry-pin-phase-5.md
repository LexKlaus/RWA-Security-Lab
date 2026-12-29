# ADR-0019 Foundry stays on v1.10.1 in Phase 5

- Status: Accepted (2026-12-29, Phase 5). Re-evaluation requested by ADR-0013.

**Context.** ADR-0013 kept Foundry v1.10.1 through Phase 4 and asked for a new decision before Phase 5. The latest
release tag is still v1.11.0.

The changelog (https://www.getfoundry.sh/changelog, read on 2026-12-29) lists for v1.11.0:

- security: the `ecdsa` library is updated for RUSTSEC-2026-0675, and RPC header values no longer appear in errors;
- changes that need work here: gas figures and snapshots differ, and only `vm.skip` skips a fuzz test.

**Decision.** Stay on v1.10.1 for Phase 5. No new feature is needed, the lab signs only with public Anvil keys and
generated label accounts, and no RPC call carries a secret header, so both security changes have little effect here.
The same version keeps the regression runs comparable with Phases 1-4.

**Consequences.** No change to images, checksums or CI. **Upgrade at the start of Phase 6**, before the full tool
run and the dependency audit, because a known advisory in a pinned tool is a finding that audit would report. The
advisory itself was not analysed, only its mention in the changelog.

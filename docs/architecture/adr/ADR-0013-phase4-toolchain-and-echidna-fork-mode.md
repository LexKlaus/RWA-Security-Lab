# ADR-0013 Phase 4 toolchain: stay on Foundry 1.10.1, run Echidna 2.4.0 in fork mode

- Status: Accepted (2026-12-28, Phase 4)

**Context.** ADR-0003 pins every tool and asks for a decision before Phase 4 on the newer Foundry release. On
2026-12-28 the latest releases were Foundry v1.11.0 and Echidna v2.4.0. Phase 4 adds property-based fuzzing with
Echidna (ROADMAP). All lab contracts inherit `LabNetworkGuard` (CTL-33), whose constructor refuses any chain other
than 31337/31338. Echidna's EVM (hevm) reports a fixed chain id, and Echidna 2.4.0 supports no chain-id option or
`chainId` cheatcode (checked: the option is reported as unused and the cheatcode is absent), so the lab contracts
cannot be deployed inside Echidna.

**Decision.**

1. **Foundry stays on v1.10.1.** Nothing in Phases 1-4 needs v1.11.0, and changing the compiler driver in the
   middle of a phase would make the evidence of Phases 1-3 harder to compare. Re-evaluate before Phase 5.
2. **Echidna 2.4.0** runs in **fork mode** against the local chain-A Anvil node after the Phase 4 end-to-end run
   (`infrastructure/scripts/echidna-check.sh`). The harness (`contracts/echidna/RedemptionEchidna.sol`) calls the
   real deployed contracts and acts as investors, settler, oracle operator and governance with `hevm.prank`.
   The guard is **not** weakened or bypassed for testing.
3. Echidna compiles with plain solc 0.8.39 from `PATH` through crytic-compile 0.4.2 (locked in
   `infrastructure/echidna/uv.lock`), run from an empty directory so crytic-compile does not pick up the Foundry
   project (which would run `forge clean` and try to download solc).
4. The Echidna release publishes no checksum file. The tarball digest
   `a77a90501dd6269e12807156e9d409b160ce0c87fbb36fe323a896a4fb7a2d1d` was recorded at first download (trust on
   first use) and is verified by BuildKit in the Docker test runner.

**Consequences.** The Echidna properties test the deployed system end to end, including governance wiring, but
need a running node and the e2e state. Bridge delivery cannot be fuzzed in Echidna because the endpoint checks
`block.chainid` at run time; bridge conservation is covered by the Foundry invariant suite (INV-11..13), which can
switch chain ids. TOFU on the Echidna digest is weaker than a vendor checksum; recorded as residual risk under
CTL-32.

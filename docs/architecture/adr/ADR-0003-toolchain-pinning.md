# ADR-0003 Toolchain and dependency pinning

- Status: Accepted (2026-12-15)
- Related: TM-040 (compromised dependency), CTL-32, SR-33

**Context.** Compilers, libraries, images and CI actions become part of the trusted computing base. Floating
versions make builds non-reproducible and widen the supply-chain attack surface.

**Decision.** Versions verified on 2026-12-15 against official sources (GitHub release tags via `git ls-remote`,
npm and PyPI registries, Docker Hub, vendor announcements):

| Component | Pin | How it is pinned | Note |
|---|---|---|---|
| Foundry | v1.10.1 | Release tarball SHA-256 (amd64 `577ba554…`, arm64 `a040ac0f…`) verified by BuildKit `ADD --checksum` | We built our own Anvil image rather than using `ghcr.io/foundry-rs/foundry` so the checksum is verified at build time. The upstream image is a valid alternative. |
| solc | 0.8.39 | `solc_version` in `foundry.toml`, `auto_detect_solc = false` | 0.8.39 fixes a storage-corruption bug when copying recursive structs between overlapping storage locations. EVM target `osaka` (solc default). |
| OpenZeppelin Contracts | v5.7.0 | git submodule at commit `cab19933…` | Released 2026-07-30 and described by OpenZeppelin as production-ready. Note: npm's `latest` dist-tag still pointed to 5.6.1 on 2026-12-15 (5.7.0 tagged `dev`); we use the git tag, not npm. Re-evaluate at each phase gate. |
| forge-std | v1.18.0 | git submodule at commit `429be6ed…` | |
| Python deps | exact `==` pins | `uv.lock` (hashes) for root tools and backend | |
| PostgreSQL | 18.7-alpine | image digest | PG 18 stores data under `/var/lib/postgresql/<major>/docker`; the volume mounts `/var/lib/postgresql`. |
| Python base image | 3.13-slim-bookworm | image digest | |
| Debian base (Anvil) | bookworm-slim | image digest | |
| GitHub Actions | checkout v7.0.1, setup-python v7.1.0, setup-uv v10.4.2, foundry-toolchain v1.9.2 | full commit SHAs | |
| Security tools | Slither 0.11.6, Semgrep 1.189.0, Gitleaks 8.30.1 (tarball SHA-256 checked against the release checksums file), Echidna 2.4.0 (Phase 4) | exact versions in CI | |

**Consequences.** + Reproducible builds; tampering with a pinned artefact fails the build. - Upgrades are manual:
change version and checksum/digest together, re-run all tests, update this ADR. An SBOM (CycloneDX) is planned
for Phase 6.

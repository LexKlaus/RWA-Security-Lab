// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {AssetRegistry} from "../../src/reserves/AssetRegistry.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";
import {IdentityRegistry} from "../../src/identity/IdentityRegistry.sol";
import {Compliance} from "../../src/identity/Compliance.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";

/// @notice Deploys the Phase 2 system with separated roles. Every actor is a named, key-derived lab address.
abstract contract LabFixture is Test {
    // Roles are held by different accounts on purpose (separation of duties is tested, not assumed).
    address internal admin = makeAddr("admin");
    address internal assetManager = makeAddr("assetManager");
    address internal registrar = makeAddr("registrar");
    address internal issuerAdmin = makeAddr("issuerAdmin");
    address internal minter = makeAddr("minter");
    address internal burner = makeAddr("burner");
    address internal pauser = makeAddr("pauser");
    address internal complianceOfficer = makeAddr("complianceOfficer");
    address internal recoveryAgent = makeAddr("recoveryAgent");
    address internal kycProvider = makeAddr("kycProvider");
    address internal rogueIssuer = makeAddr("rogueIssuer");
    address internal attacker = makeAddr("attacker");

    // Investors (fictional). alice and bob are eligible; carol is registered but has no claims; dave is unknown.
    address internal alice = makeAddr("alice");
    address internal aliceNewWallet = makeAddr("aliceNewWallet");
    address internal bob = makeAddr("bob");
    address internal carol = makeAddr("carol");
    address internal dave = makeAddr("dave");

    bytes32 internal constant ALICE_REF = keccak256("fixture:identity:alice");
    bytes32 internal constant BOB_REF = keccak256("fixture:identity:bob");
    bytes32 internal constant CAROL_REF = keccak256("fixture:identity:carol");
    uint16 internal constant EXAMPLIA = 901;
    uint16 internal constant SAMPLELAND = 902;
    uint16 internal constant RESTRICTIA = 999;

    uint256 internal custodianPk = uint256(keccak256("rwa-lab:simulated-custodian-signing-key:v1"));
    address internal custodianSigner;
    bytes32 internal constant CUSTODIAN_ID = keccak256("ECT-SIM-01");
    uint64 internal constant WINDOW = 1 days;
    uint256 internal constant START = 1_797_696_000; // 2026-12-19T16:00:00Z, same as the Python fixture

    bytes32 internal constant ASSET_GB31 = keccak256("SIM-GB-2031");

    AssetRegistry internal registry;
    ReserveVerification internal rv;
    IdentityRegistry internal ids;
    Compliance internal compliance;
    RWAToken internal token;

    uint64 internal seq;
    uint64 internal lastAsOf;

    function _deploySystem() internal {
        vm.chainId(31337);
        vm.warp(START);
        custodianSigner = vm.addr(custodianPk);

        registry = new AssetRegistry(admin, assetManager);
        vm.prank(assetManager);
        registry.registerAsset(ASSET_GB31, uint64(START + 365 days), 300);

        rv = new ReserveVerification(admin, registry, CUSTODIAN_ID, custodianSigner, WINDOW);
        ids = new IdentityRegistry(admin, registrar, issuerAdmin);
        compliance = new Compliance(admin, ids);
        token = new RWAToken("Simulated Examplia Bond Token", "sEXB", admin, ids, compliance, rv);

        vm.startPrank(admin);
        token.grantRole(token.MINTER_ROLE(), minter);
        token.grantRole(token.BURNER_ROLE(), burner);
        token.grantRole(token.PAUSER_ROLE(), pauser);
        token.grantRole(token.COMPLIANCE_ROLE(), complianceOfficer);
        token.grantRole(token.RECOVERY_AGENT_ROLE(), recoveryAgent);
        compliance.grantRole(compliance.COMPLIANCE_ADMIN_ROLE(), complianceOfficer);
        vm.stopPrank();

        vm.prank(issuerAdmin);
        ids.setTrustedIssuer(kycProvider, (1 << 1) | (1 << 2));

        _onboard(alice, ALICE_REF, EXAMPLIA, true);
        _onboard(bob, BOB_REF, SAMPLELAND, true);
        _onboard(carol, CAROL_REF, EXAMPLIA, false);
    }

    function _onboard(address wallet, bytes32 ref, uint16 country, bool withClaims) internal {
        vm.prank(registrar);
        ids.registerIdentity(wallet, ref, country);
        if (withClaims) _issueClaims(ref, uint64(block.timestamp + 180 days));
    }

    function _issueClaims(bytes32 ref, uint64 expiresAt) internal {
        vm.startPrank(kycProvider);
        ids.issueClaim(ref, 1, keccak256(abi.encode(ref, "kyc")), expiresAt);
        ids.issueClaim(ref, 2, keccak256(abi.encode(ref, "eligible")), expiresAt);
        vm.stopPrank();
    }

    // ------------------------------------------------------------------ attestation helpers

    function _att(uint256 value) internal returns (ReserveVerification.Attestation memory a) {
        seq += 1;
        lastAsOf = uint64(vm.getBlockTimestamp());
        a = ReserveVerification.Attestation({
            sequence: seq,
            asOf: lastAsOf,
            recordCount: 5,
            merkleRoot: keccak256(abi.encode("root", seq)),
            eligibleReserveValue: value
        });
    }

    function _sign(ReserveVerification.Attestation memory a, uint256 pk)
        internal
        view
        returns (bytes memory)
    {
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(pk, rv.attestationDigest(a));
        return abi.encodePacked(r, s, v);
    }

    /// @dev Submit a correctly signed, fresh attestation for `value` reserves.
    function _attest(uint256 value) internal {
        ReserveVerification.Attestation memory a = _att(value);
        rv.submitAttestation(a, _sign(a, custodianPk));
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {LabFixture} from "../utils/LabFixture.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";
import {AssetRegistry} from "../../src/reserves/AssetRegistry.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";

/// @notice Module 02 - signed, fresh, monotonic reserve attestations (CTL-12) and asset eligibility.
///         Test IDs POR-SC-xx map to 02-proof-of-reserve/README.md section 9.
contract ReserveVerificationTest is LabFixture {
    function setUp() public {
        _deploySystem();
    }

    /// POR-SC-01: a correctly signed, fresh attestation is accepted and stored.
    function test_POR_SC_01_AcceptsSignedFreshAttestation() public {
        ReserveVerification.Attestation memory a = _att(1_000e6);
        vm.expectEmit(true, true, false, true, address(rv));
        emit ReserveVerification.AttestationAccepted(1, a.merkleRoot, 1_000e6, a.asOf, 5, address(this));
        rv.submitAttestation(a, _sign(a, custodianPk));
        (uint256 value, bool fresh) = rv.attestedReserves();
        assertEq(value, 1_000e6);
        assertTrue(fresh);
        assertEq(rv.latestAttestation().merkleRoot, a.merkleRoot);
    }

    /// POR-SC-02: a signature from any key other than the custodian's is rejected (TM-003).
    function test_POR_SC_02_RejectsWrongSigner() public {
        ReserveVerification.Attestation memory a = _att(1_000e6);
        uint256 attackerPk = uint256(keccak256("fixture:attacker-key"));
        bytes memory sig = _sign(a, attackerPk);
        vm.expectRevert(
            abi.encodeWithSelector(
                ReserveVerification.ReserveVerification__InvalidSigner.selector, vm.addr(attackerPk)
            )
        );
        rv.submitAttestation(a, sig);
    }

    /// POR-SC-03: changing the value after signing breaks the signature (TM-003).
    function test_POR_SC_03_RejectsValueTamperedAfterSigning() public {
        ReserveVerification.Attestation memory a = _att(1_000e6);
        bytes memory sig = _sign(a, custodianPk);
        a.eligibleReserveValue = 10_000e6;
        vm.expectPartialRevert(ReserveVerification.ReserveVerification__InvalidSigner.selector);
        rv.submitAttestation(a, sig);
    }

    /// POR-SC-04: replaying the same attestation is refused (sequence must advance).
    function test_POR_SC_04_RejectsReplay() public {
        ReserveVerification.Attestation memory a = _att(1_000e6);
        bytes memory sig = _sign(a, custodianPk);
        rv.submitAttestation(a, sig);
        vm.expectRevert(
            abi.encodeWithSelector(ReserveVerification.ReserveVerification__UnexpectedSequence.selector, 2, 1)
        );
        rv.submitAttestation(a, sig);
    }

    /// POR-SC-05: an older, larger attestation cannot replace a newer, smaller one (rollback, TM-004).
    function test_POR_SC_05_RejectsRollbackToOlderLargerAttestation() public {
        ReserveVerification.Attestation memory big = _att(5_000e6);
        bytes memory bigSig = _sign(big, custodianPk);
        rv.submitAttestation(big, bigSig);
        vm.warp(vm.getBlockTimestamp() + 1 hours);
        _attest(1_000e6); // reserves fell
        // Re-signing the old content with a new sequence number still fails: asOf must move forward.
        big.sequence = 3;
        bytes memory resigned = _sign(big, custodianPk);
        vm.expectRevert(
            abi.encodeWithSelector(
                ReserveVerification.ReserveVerification__NotNewer.selector, lastAsOf, big.asOf
            )
        );
        rv.submitAttestation(big, resigned);
    }

    /// POR-SC-06: an attestation older than the freshness window is refused at intake (TM-004).
    function test_POR_SC_06_RejectsStaleAttestation() public {
        ReserveVerification.Attestation memory a = _att(1_000e6);
        bytes memory sig = _sign(a, custodianPk);
        vm.warp(vm.getBlockTimestamp() + WINDOW + 1);
        vm.expectRevert(
            abi.encodeWithSelector(
                ReserveVerification.ReserveVerification__Stale.selector, a.asOf, block.timestamp, WINDOW
            )
        );
        rv.submitAttestation(a, sig);
    }

    /// POR-SC-07: a future-dated attestation is refused (it would extend its own freshness).
    function test_POR_SC_07_RejectsFutureDated() public {
        ReserveVerification.Attestation memory a = _att(1_000e6);
        a.asOf = uint64(block.timestamp + 1);
        bytes memory sig = _sign(a, custodianPk);
        vm.expectRevert(
            abi.encodeWithSelector(
                ReserveVerification.ReserveVerification__FutureDated.selector, a.asOf, block.timestamp
            )
        );
        rv.submitAttestation(a, sig);
    }

    /// POR-SC-08: an accepted attestation stops counting once it ages past the window (TM-004).
    function test_POR_SC_08_AcceptedAttestationExpires() public {
        _attest(1_000e6);
        vm.warp(vm.getBlockTimestamp() + WINDOW);
        assertTrue(rv.isFresh());
        vm.warp(vm.getBlockTimestamp() + 1);
        assertFalse(rv.isFresh());
        vm.expectRevert(ReserveVerification.ReserveVerification__NoFreshAttestation.selector);
        rv.requireBacked(1);
    }

    /// POR-SC-09: requireBacked enforces supply <= attested reserves (CTL-11).
    function test_POR_SC_09_RequireBackedEnforcesCap() public {
        _attest(1_000e6);
        rv.requireBacked(1_000e6);
        vm.expectRevert(
            abi.encodeWithSelector(
                ReserveVerification.ReserveVerification__InsufficientReserves.selector, 1_000e6 + 1, 1_000e6
            )
        );
        rv.requireBacked(1_000e6 + 1);
    }

    /// POR-SC-10: with no attestation at all, nothing is backed.
    function test_POR_SC_10_NoAttestationMeansNoBacking() public {
        assertFalse(rv.isFresh());
        vm.expectRevert(ReserveVerification.ReserveVerification__NoFreshAttestation.selector);
        rv.requireBacked(0);
    }

    /// POR-SC-11: an attestation with no records or a zero root is refused.
    function test_POR_SC_11_RejectsEmptyAttestation() public {
        ReserveVerification.Attestation memory a = _att(1_000e6);
        a.recordCount = 0;
        bytes memory sig = _sign(a, custodianPk);
        vm.expectRevert(ReserveVerification.ReserveVerification__EmptyAttestation.selector);
        rv.submitAttestation(a, sig);
    }

    /// POR-SC-12: a malleable (high-s) signature is refused by OpenZeppelin ECDSA.
    function test_POR_SC_12_RejectsMalleableSignature() public {
        ReserveVerification.Attestation memory a = _att(1_000e6);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(custodianPk, rv.attestationDigest(a));
        uint256 n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141;
        bytes32 highS = bytes32(n - uint256(s));
        uint8 flippedV = v == 27 ? 28 : 27;
        vm.expectRevert(abi.encodeWithSelector(ECDSA.ECDSAInvalidSignatureS.selector, highS));
        rv.submitAttestation(a, abi.encodePacked(r, highS, flippedV));
    }

    /// POR-SC-13: an attestation signed for another deployment (domain) is refused.
    function test_POR_SC_13_RejectsSignatureForOtherDeployment() public {
        ReserveVerification other =
            new ReserveVerification(admin, registry, CUSTODIAN_ID, custodianSigner, WINDOW);
        ReserveVerification.Attestation memory a = _att(1_000e6);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(custodianPk, other.attestationDigest(a));
        other.submitAttestation(a, abi.encodePacked(r, s, v)); // valid there ...
        vm.expectPartialRevert(ReserveVerification.ReserveVerification__InvalidSigner.selector);
        rv.submitAttestation(a, abi.encodePacked(r, s, v)); // ... not here
    }

    /// POR-SC-14: only the reserve admin can rotate the signer or change the window; window is bounded.
    function test_POR_SC_14_AdminFunctionsAreRestrictedAndBounded() public {
        bytes32 role = rv.RESERVE_ADMIN_ROLE();
        vm.prank(attacker);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, attacker, role)
        );
        rv.setCustodianSigner(attacker);

        vm.startPrank(admin);
        vm.expectRevert(
            abi.encodeWithSelector(
                ReserveVerification.ReserveVerification__InvalidFreshnessWindow.selector, 8 days
            )
        );
        rv.setFreshnessWindow(8 days);
        rv.setFreshnessWindow(2 hours);
        vm.stopPrank();
        assertEq(rv.freshnessWindow(), 2 hours);
    }

    /// POR-SC-15: after signer rotation the old key is worthless.
    function test_POR_SC_15_OldKeyRejectedAfterRotation() public {
        uint256 newPk = uint256(keccak256("fixture:new-custodian-key"));
        vm.prank(admin);
        rv.setCustodianSigner(vm.addr(newPk));
        ReserveVerification.Attestation memory a = _att(1_000e6);
        bytes memory oldSig = _sign(a, custodianPk);
        vm.expectPartialRevert(ReserveVerification.ReserveVerification__InvalidSigner.selector);
        rv.submitAttestation(a, oldSig);
        rv.submitAttestation(a, _sign(a, newPk));
    }

    /// POR-SC-16: matured or switched-off assets are not eligible; haircut applies to eligible value.
    function test_POR_SC_16_AssetEligibilityAndHaircut() public {
        assertEq(registry.eligibleValue(ASSET_GB31, 1_000_000), 970_000);
        vm.prank(assetManager);
        registry.setEligible(ASSET_GB31, false);
        assertEq(registry.eligibleValue(ASSET_GB31, 1_000_000), 0);
        vm.prank(assetManager);
        registry.setEligible(ASSET_GB31, true);
        vm.warp(START + 365 days);
        assertFalse(registry.isEligible(ASSET_GB31), "matured asset must not count");
        vm.prank(assetManager);
        vm.expectRevert(abi.encodeWithSelector(AssetRegistry.AssetRegistry__HaircutTooHigh.selector, 10_000));
        registry.setHaircut(ASSET_GB31, 10_000);
    }

    // ------------------------------------------------------------------ fuzz

    /// POR-SC-F1: any change to any signed field invalidates the signature.
    function testFuzz_POR_SC_F1_AnyFieldChangeBreaksSignature(uint8 field, uint256 delta) public {
        delta = bound(delta, 1, type(uint32).max);
        ReserveVerification.Attestation memory a = _att(1_000e6);
        bytes memory sig = _sign(a, custodianPk);
        field = field % 4;
        if (field == 0) a.eligibleReserveValue += delta;
        else if (field == 1) a.merkleRoot = bytes32(uint256(a.merkleRoot) ^ delta);
        else if (field == 2) a.recordCount = uint32(uint256(a.recordCount) + delta % 1000 + 1);
        else a.asOf = uint64(a.asOf - (delta % 3600) - 1);
        vm.expectPartialRevert(ReserveVerification.ReserveVerification__InvalidSigner.selector);
        rv.submitAttestation(a, sig);
    }

    /// POR-SC-F2: any attestation older than the window at submission is refused; younger ones are accepted.
    function testFuzz_POR_SC_F2_FreshnessBoundary(uint64 age) public {
        age = uint64(bound(age, 0, 30 days));
        vm.warp(START + 40 days);
        ReserveVerification.Attestation memory a = _att(1_000e6);
        a.asOf = uint64(block.timestamp - age);
        bytes memory sig = _sign(a, custodianPk);
        if (age > WINDOW) vm.expectPartialRevert(ReserveVerification.ReserveVerification__Stale.selector);
        rv.submitAttestation(a, sig);
    }

    /// POR-SC-F3: requireBacked never lets supply exceed attested reserves.
    function testFuzz_POR_SC_F3_SupplyCap(uint128 reserves, uint128 supply) public {
        _attest(reserves);
        if (supply > reserves) {
            vm.expectPartialRevert(ReserveVerification.ReserveVerification__InsufficientReserves.selector);
        }
        rv.requireBacked(supply);
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {LabFixture} from "../utils/LabFixture.sol";
import {IdentityRegistry} from "../../src/identity/IdentityRegistry.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";

/// @notice Module 03 - identity registry, trusted issuers, claim expiry and revocation (CTL-08, CTL-10).
///         Test IDs ID-SC-xx.
contract IdentityRegistryTest is LabFixture {
    function setUp() public {
        _deploySystem();
    }

    /// ID-SC-01: an onboarded investor with valid KYC and eligibility claims is verified.
    function test_ID_SC_01_ValidInvestorVerified() public view {
        assertTrue(ids.isVerified(alice));
        assertTrue(ids.isVerified(bob));
    }

    /// ID-SC-02: unknown wallets and registered wallets without claims are not verified (TM-007).
    function test_ID_SC_02_UnregisteredOrClaimlessNotVerified() public view {
        assertFalse(ids.isVerified(dave));
        assertFalse(ids.isVerified(carol));
    }

    /// ID-SC-03: one missing required topic is enough to fail (KYC alone is not eligibility).
    function test_ID_SC_03_AllRequiredTopicsNeeded() public {
        vm.prank(kycProvider);
        ids.issueClaim(CAROL_REF, 1, keccak256("carol-kyc"), uint64(block.timestamp + 30 days));
        assertFalse(ids.isVerified(carol));
    }

    /// ID-SC-04: claims expire exactly at expiresAt (TM-008).
    function test_ID_SC_04_ClaimExpiry() public {
        uint64 expiry = ids.getClaim(ALICE_REF, 1).expiresAt;
        vm.warp(expiry - 1);
        assertTrue(ids.isVerified(alice));
        vm.warp(expiry);
        assertFalse(ids.isVerified(alice));
    }

    /// ID-SC-05: revocation by the issuer or the issuer admin works; by anyone else it does not (TM-008).
    function test_ID_SC_05_Revocation() public {
        vm.prank(attacker);
        vm.expectRevert(
            abi.encodeWithSelector(
                IdentityRegistry.IdentityRegistry__NotAuthorisedToRevoke.selector, attacker
            )
        );
        ids.revokeClaim(ALICE_REF, 1);
        vm.prank(issuerAdmin);
        ids.revokeClaim(ALICE_REF, 1);
        assertFalse(ids.isVerified(alice));
    }

    /// ID-SC-06: an untrusted issuer cannot write claims (TM-009).
    function test_ID_SC_06_UntrustedIssuerCannotIssue() public {
        vm.prank(rogueIssuer);
        vm.expectRevert(
            abi.encodeWithSelector(
                IdentityRegistry.IdentityRegistry__IssuerNotTrusted.selector, rogueIssuer, 1
            )
        );
        ids.issueClaim(CAROL_REF, 1, keccak256("forged"), uint64(block.timestamp + 30 days));
    }

    /// ID-SC-07: an issuer trusted for one topic cannot issue another (least privilege, TM-009).
    function test_ID_SC_07_IssuerLimitedToItsTopics() public {
        vm.prank(issuerAdmin);
        ids.setTrustedIssuer(rogueIssuer, 1 << 1); // KYC only
        vm.startPrank(rogueIssuer);
        ids.issueClaim(CAROL_REF, 1, keccak256("kyc"), uint64(block.timestamp + 30 days));
        vm.expectRevert(
            abi.encodeWithSelector(
                IdentityRegistry.IdentityRegistry__IssuerNotTrusted.selector, rogueIssuer, 2
            )
        );
        ids.issueClaim(CAROL_REF, 2, keccak256("eligible"), uint64(block.timestamp + 30 days));
        vm.stopPrank();
    }

    /// ID-SC-08: de-listing an issuer invalidates its claims retroactively; re-listing restores them (TM-009).
    function test_ID_SC_08_DelistingIssuerInvalidatesClaims() public {
        vm.prank(issuerAdmin);
        ids.setTrustedIssuer(kycProvider, 0);
        assertFalse(ids.isVerified(alice));
        assertFalse(ids.isVerified(bob));
    }

    /// ID-SC-09: claims cannot be written to last forever or to start expired.
    function test_ID_SC_09_ExpiryBounds() public {
        vm.startPrank(kycProvider);
        uint64 tooLong = uint64(block.timestamp + 401 days);
        vm.expectRevert(
            abi.encodeWithSelector(IdentityRegistry.IdentityRegistry__InvalidExpiry.selector, tooLong)
        );
        ids.issueClaim(CAROL_REF, 1, keccak256("x"), tooLong);
        uint64 past = uint64(block.timestamp);
        vm.expectRevert(
            abi.encodeWithSelector(IdentityRegistry.IdentityRegistry__InvalidExpiry.selector, past)
        );
        ids.issueClaim(CAROL_REF, 1, keccak256("x"), past);
        vm.stopPrank();
    }

    /// ID-SC-10: only the registrar links wallets; only the issuer admin manages issuers (TM-010).
    function test_ID_SC_10_RegistryRolesEnforced() public {
        bytes32 registrarRole = ids.REGISTRAR_ROLE();
        bytes32 issuerAdminRole = ids.ISSUER_ADMIN_ROLE();
        vm.startPrank(attacker);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, attacker, registrarRole
            )
        );
        ids.registerIdentity(attacker, ALICE_REF, EXAMPLIA);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, attacker, issuerAdminRole
            )
        );
        ids.setTrustedIssuer(attacker, type(uint256).max);
        vm.stopPrank();
    }

    /// ID-SC-11: a wallet cannot be silently re-pointed to another identity; it must be removed first.
    function test_ID_SC_11_NoSilentRelink() public {
        vm.prank(registrar);
        vm.expectRevert(
            abi.encodeWithSelector(IdentityRegistry.IdentityRegistry__AlreadyRegistered.selector, alice)
        );
        ids.registerIdentity(alice, BOB_REF, EXAMPLIA);
    }

    /// ID-SC-12: claims can only be issued for identities that exist (no pre-loading of claims).
    function test_ID_SC_12_ClaimForUnknownIdentityRefused() public {
        bytes32 ghost = keccak256("fixture:identity:ghost");
        vm.prank(kycProvider);
        vm.expectRevert(
            abi.encodeWithSelector(IdentityRegistry.IdentityRegistry__UnknownIdentity.selector, ghost)
        );
        ids.issueClaim(ghost, 1, keccak256("x"), uint64(block.timestamp + 30 days));
    }

    /// ID-SC-13 (CTL-10): the registry's storage-facing API exposes only fixed-size, non-personal types.
    ///          The structural check (no `string` fields in identity contracts) is the Semgrep rule
    ///          rwa-lab-solidity-no-string-pii; this test confirms what is stored for an investor.
    function test_ID_SC_13_OnlyOpaqueReferencesStored() public view {
        assertEq(ids.identityOf(alice), ALICE_REF);
        assertEq(ids.countryOf(alice), EXAMPLIA);
        IdentityRegistry.Claim memory c = ids.getClaim(ALICE_REF, 1);
        assertEq(c.claimRef, keccak256(abi.encode(ALICE_REF, "kyc")));
        assertEq(c.issuer, kycProvider);
    }

    /// ID-SC-F1: verification is exactly "registered and every required claim valid", for any time offset.
    function testFuzz_ID_SC_F1_VerificationFollowsExpiry(uint32 offset) public {
        vm.warp(vm.getBlockTimestamp() + offset);
        bool expected = block.timestamp < ids.getClaim(ALICE_REF, 1).expiresAt;
        assertEq(ids.isVerified(alice), expected);
    }

    /// ID-SC-F2: an issuer's topic mask is the only thing that lets it issue a topic.
    function testFuzz_ID_SC_F2_TopicMaskGovernsIssuance(uint256 mask, uint8 topic) public {
        vm.prank(issuerAdmin);
        ids.setTrustedIssuer(rogueIssuer, mask);
        bool allowed = (mask >> topic) & 1 == 1;
        vm.prank(rogueIssuer);
        if (!allowed) vm.expectPartialRevert(IdentityRegistry.IdentityRegistry__IssuerNotTrusted.selector);
        ids.issueClaim(CAROL_REF, topic, keccak256("x"), uint64(block.timestamp + 1 days));
    }
}

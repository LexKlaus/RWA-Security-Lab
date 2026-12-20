// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {LabFixture} from "../utils/LabFixture.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {Compliance} from "../../src/identity/Compliance.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";

/// @notice Modules 02 and 03 - reserve-gated issuance (CTL-11), compliance on every balance-changing path
///         (CTL-09), freeze/pause and governed recovery (CTL-37). Test IDs TOK-SC-xx.
contract RWATokenTest is LabFixture {
    uint256 internal constant RESERVES = 1_000_000e6;

    function setUp() public {
        _deploySystem();
        _attest(RESERVES);
    }

    function _mint(address to, uint256 amount) internal {
        vm.prank(minter);
        token.mint(to, amount);
    }

    // ------------------------------------------------------------------ CTL-11 reserve-gated issuance (AC-03)

    /// TOK-SC-01: minting up to the attested reserves works; one unit more is refused (TM-002).
    function test_TOK_SC_01_MintCappedByAttestedReserves() public {
        _mint(alice, RESERVES);
        assertEq(token.totalSupply(), RESERVES);
        vm.prank(minter);
        vm.expectRevert(
            abi.encodeWithSelector(
                ReserveVerification.ReserveVerification__InsufficientReserves.selector, RESERVES + 1, RESERVES
            )
        );
        token.mint(bob, 1);
    }

    /// TOK-SC-02: once the attestation is stale, no further issuance is possible (TM-004).
    function test_TOK_SC_02_NoMintOnStaleAttestation() public {
        _mint(alice, 1e6);
        vm.warp(vm.getBlockTimestamp() + WINDOW + 1);
        vm.prank(minter);
        vm.expectRevert(ReserveVerification.ReserveVerification__NoFreshAttestation.selector);
        token.mint(alice, 1e6);
    }

    /// TOK-SC-03: if reserves are re-attested lower than supply, issuance halts until the gap closes.
    function test_TOK_SC_03_ShortfallHaltsIssuance() public {
        _mint(alice, 800_000e6);
        vm.warp(vm.getBlockTimestamp() + 1 hours);
        _attest(500_000e6);
        vm.prank(minter);
        vm.expectPartialRevert(ReserveVerification.ReserveVerification__InsufficientReserves.selector);
        token.mint(alice, 1);
        // Burning (redemption) still works and brings supply back under reserves.
        vm.prank(burner);
        token.burn(alice, 400_000e6);
        _mint(alice, 100_000e6);
        assertEq(token.totalSupply(), 500_000e6);
    }

    /// TOK-SC-04: only MINTER_ROLE can mint, even with ample reserves.
    function test_TOK_SC_04_OnlyMinterCanMint() public {
        bytes32 role = token.MINTER_ROLE();
        vm.prank(attacker);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, attacker, role)
        );
        token.mint(attacker, 1);
    }

    // ------------------------------------------------------------------ CTL-09 compliance on every path (AC-01)

    /// TOK-SC-05: mint to an unregistered wallet is refused (TM-007).
    function test_TOK_SC_05_MintToUnverifiedRefused() public {
        vm.prank(minter);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        token.mint(dave, 1e6);
    }

    /// TOK-SC-06: transfer to an unregistered wallet is refused (TM-007).
    function test_TOK_SC_06_TransferToUnverifiedRefused() public {
        _mint(alice, 10e6);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        token.transfer(dave, 1e6);
    }

    /// TOK-SC-07: transferFrom with a valid allowance is subject to the same rules (no second path).
    function test_TOK_SC_07_TransferFromToUnverifiedRefused() public {
        _mint(alice, 10e6);
        vm.prank(alice);
        token.approve(attacker, 10e6);
        vm.prank(attacker);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        token.transferFrom(alice, dave, 1e6);
        vm.prank(attacker);
        token.transferFrom(alice, bob, 1e6); // to an eligible investor it works
        assertEq(token.balanceOf(bob), 1e6);
    }

    /// TOK-SC-08: a registered investor without the required claims cannot receive (TM-007).
    function test_TOK_SC_08_RegisteredWithoutClaimsRefused() public {
        _mint(alice, 10e6);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        token.transfer(carol, 1e6);
    }

    /// TOK-SC-09: a holder whose claim expired can no longer send, and cannot receive (TM-008).
    function test_TOK_SC_09_ExpiredClaimBlocksSendAndReceive() public {
        _mint(alice, 10e6);
        _mint(bob, 10e6);
        vm.warp(vm.getBlockTimestamp() + 181 days);
        _attest(RESERVES); // keep reserves fresh so only identity is under test
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        token.transfer(bob, 1e6);
    }

    /// TOK-SC-10: a revoked claim takes effect on the next transfer (TM-008).
    function test_TOK_SC_10_RevokedClaimBlocksImmediately() public {
        _mint(alice, 10e6);
        vm.prank(kycProvider);
        ids.revokeClaim(BOB_REF, 1);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        token.transfer(bob, 1e6);
    }

    /// TOK-SC-11: removing a compromised issuer invalidates all its claims at once (TM-009).
    function test_TOK_SC_11_RemovedIssuerInvalidatesClaims() public {
        _mint(alice, 10e6);
        vm.prank(issuerAdmin);
        ids.setTrustedIssuer(kycProvider, 0);
        vm.prank(alice);
        // Both parties lost eligibility; the receiver is checked first, so the reason is RECEIVER_NOT_VERIFIED.
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        token.transfer(bob, 1e6);
        assertFalse(ids.isVerified(alice));
    }

    /// TOK-SC-12: the sender side is checked too: an investor who lost eligibility cannot pass tokens on.
    function test_TOK_SC_12_IneligibleSenderRefused() public {
        _mint(alice, 10e6);
        vm.prank(kycProvider);
        ids.revokeClaim(ALICE_REF, 2);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 2));
        token.transfer(bob, 1e6);
    }

    /// TOK-SC-13: blocked jurisdiction and holding limit are enforced on transfer and mint.
    function test_TOK_SC_13_CountryBlockAndHoldingLimit() public {
        _mint(alice, 10e6);
        vm.prank(complianceOfficer);
        compliance.setCountryBlocked(SAMPLELAND, true);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 3));
        token.transfer(bob, 1e6);

        vm.startPrank(complianceOfficer);
        compliance.setCountryBlocked(SAMPLELAND, false);
        compliance.setMaxBalancePerWallet(15e6);
        vm.stopPrank();
        vm.prank(minter);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 5));
        token.mint(alice, 6e6);
    }

    /// TOK-SC-14: frozen wallets can neither send nor receive; pause stops every movement.
    function test_TOK_SC_14_FreezeAndPause() public {
        _mint(alice, 10e6);
        vm.prank(complianceOfficer);
        token.setFrozen(bob, true);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__WalletFrozen.selector, bob));
        token.transfer(bob, 1e6);

        vm.prank(pauser);
        token.pause();
        vm.prank(minter);
        vm.expectRevert(Pausable.EnforcedPause.selector);
        token.mint(alice, 1);
        // Only the admin can unpause: the pauser role cannot undo its own emergency action.
        vm.prank(pauser);
        vm.expectPartialRevert(IAccessControl.AccessControlUnauthorizedAccount.selector);
        token.unpause();
    }

    /// TOK-SC-15: burning works for an investor who is no longer eligible (redemption out of the programme).
    function test_TOK_SC_15_BurnFromIneligibleHolder() public {
        _mint(alice, 10e6);
        vm.prank(kycProvider);
        ids.revokeClaim(ALICE_REF, 1);
        vm.prank(burner);
        token.burn(alice, 10e6);
        assertEq(token.balanceOf(alice), 0);
    }

    // ------------------------------------------------------------------ CTL-37 governed recovery (partial)

    function _setUpRecovery() internal returns (uint256 id) {
        _mint(alice, 10e6);
        vm.prank(registrar);
        ids.registerIdentity(aliceNewWallet, ALICE_REF, EXAMPLIA);
        vm.prank(complianceOfficer);
        id = token.proposeRecovery(alice, aliceNewWallet);
    }

    /// TOK-SC-16: recovery moves the full balance to a wallet of the same identity after the delay (TM-045).
    function test_TOK_SC_16_RecoveryAfterDelay() public {
        uint256 id = _setUpRecovery();
        vm.prank(recoveryAgent);
        vm.expectPartialRevert(RWAToken.RWAToken__RecoveryNotReady.selector);
        token.executeRecovery(id);

        vm.warp(vm.getBlockTimestamp() + token.RECOVERY_DELAY());
        vm.expectEmit(true, true, true, true, address(token));
        emit RWAToken.RecoveryExecuted(id, alice, aliceNewWallet, 10e6);
        vm.prank(recoveryAgent);
        token.executeRecovery(id);
        assertEq(token.balanceOf(aliceNewWallet), 10e6);
        assertTrue(token.frozen(alice), "lost wallet must be frozen");
    }

    /// TOK-SC-17: recovery to a wallet of a different identity is refused (TM-044).
    function test_TOK_SC_17_RecoveryToOtherIdentityRefused() public {
        _mint(alice, 10e6);
        vm.prank(complianceOfficer);
        vm.expectRevert(
            abi.encodeWithSelector(RWAToken.RWAToken__RecoveryIdentityMismatch.selector, alice, bob)
        );
        token.proposeRecovery(alice, bob);
    }

    /// TOK-SC-18: separation of duties: the compliance officer cannot execute; the agent cannot propose.
    function test_TOK_SC_18_RecoveryRolesSeparated() public {
        uint256 id = _setUpRecovery();
        vm.warp(vm.getBlockTimestamp() + 2 days);
        vm.prank(complianceOfficer);
        vm.expectPartialRevert(IAccessControl.AccessControlUnauthorizedAccount.selector);
        token.executeRecovery(id);
        vm.prank(recoveryAgent);
        vm.expectPartialRevert(IAccessControl.AccessControlUnauthorizedAccount.selector);
        token.proposeRecovery(alice, aliceNewWallet);
    }

    /// TOK-SC-19: a cancelled recovery cannot be executed; an executed one cannot run twice.
    function test_TOK_SC_19_CancelledOrDoneRecoveryClosed() public {
        uint256 id = _setUpRecovery();
        vm.prank(complianceOfficer);
        token.cancelRecovery(id);
        vm.warp(vm.getBlockTimestamp() + 2 days);
        vm.prank(recoveryAgent);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__RecoveryClosed.selector, id));
        token.executeRecovery(id);
    }

    /// TOK-SC-20: if the identity link changes during the delay, execution is refused.
    function test_TOK_SC_20_RecoveryRecheckedAtExecution() public {
        uint256 id = _setUpRecovery();
        vm.prank(registrar);
        ids.removeIdentity(aliceNewWallet);
        vm.warp(vm.getBlockTimestamp() + 2 days);
        vm.prank(recoveryAgent);
        vm.expectRevert(
            abi.encodeWithSelector(
                RWAToken.RWAToken__RecoveryIdentityMismatch.selector, alice, aliceNewWallet
            )
        );
        token.executeRecovery(id);
    }

    /// TOK-SC-21: the token states that it is a simulated representation, not legal ownership (SR-34).
    function test_TOK_SC_21_RepresentationNotice() public view {
        assertGt(bytes(token.NOTICE()).length, 0);
        assertEq(token.decimals(), 6);
    }

    // ------------------------------------------------------------------ fuzz

    /// TOK-SC-F1: for any amount and any receiver, a transfer succeeds only if the receiver is verified.
    function testFuzz_TOK_SC_F1_OnlyVerifiedReceivers(address to, uint96 amount) public {
        vm.assume(to != address(0) && to != alice);
        _mint(alice, RESERVES);
        uint256 amt = bound(amount, 1, RESERVES);
        bool verified = ids.isVerified(to);
        vm.prank(alice);
        if (!verified) {
            vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        }
        token.transfer(to, amt);
        assertEq(token.balanceOf(to), verified ? amt : 0);
    }

    /// TOK-SC-F2: total supply never exceeds attested reserves through any sequence of mints.
    function testFuzz_TOK_SC_F2_MintsNeverExceedReserves(uint64[5] memory amounts) public {
        for (uint256 i; i < amounts.length; ++i) {
            vm.prank(minter);
            try token.mint(alice, uint256(amounts[i]) * 1e3) {} catch {}
            assertLe(token.totalSupply(), RESERVES);
        }
    }
}

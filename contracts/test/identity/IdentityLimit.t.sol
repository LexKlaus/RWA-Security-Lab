// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {LabFixture} from "../utils/LabFixture.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {Compliance} from "../../src/identity/Compliance.sol";
import {IdentityRegistry} from "../../src/identity/IdentityRegistry.sol";

/// @notice Per-identity holding limit (CTL-09, TM-007): one investor cannot pass the limit with several wallets.
contract IdentityLimitTest is LabFixture {
    uint256 internal constant CAP = 15e6;
    address internal alice2 = makeAddr("alice-second-wallet");

    function setUp() public {
        _deploySystem();
        _attest(1_000_000e6);
        vm.prank(registrar);
        ids.registerIdentity(alice2, ALICE_REF, EXAMPLIA);
        vm.prank(complianceOfficer);
        compliance.setMaxBalancePerIdentity(CAP);
    }

    function _mintTo(address to, uint256 amount) internal {
        vm.prank(minter);
        token.mint(to, amount);
    }

    function _expectLimit() internal {
        vm.expectRevert(
            abi.encodeWithSelector(
                RWAToken.RWAToken__TransferNotCompliant.selector, compliance.IDENTITY_LIMIT_EXCEEDED()
            )
        );
    }

    /// IDL-SC-01: issuance to a second wallet counts towards the same identity.
    function test_IDL_SC_01_SecondWalletCannotExceedLimitByMint() public {
        _mintTo(alice, 10e6);
        _expectLimit();
        vm.prank(minter);
        token.mint(alice2, 5e6 + 1);
        _mintTo(alice2, 5e6); // exactly at the limit is allowed
        assertEq(token.identityBalanceOf(ALICE_REF), CAP);
    }

    /// IDL-SC-02: the same rule applies to a transfer from another investor.
    function test_IDL_SC_02_SecondWalletCannotExceedLimitByTransfer() public {
        _mintTo(alice, 10e6);
        _mintTo(bob, 10e6);
        _expectLimit();
        vm.prank(bob);
        token.transfer(alice2, 6e6);
    }

    /// IDL-SC-03: an investor at the limit can still move units between their own wallets.
    function test_IDL_SC_03_OwnWalletMoveAllowedAtLimit() public {
        _mintTo(alice, CAP);
        vm.prank(alice);
        token.transfer(alice2, 4e6);
        assertEq(token.balanceOf(alice2), 4e6);
        assertEq(token.identityBalanceOf(ALICE_REF), CAP);
    }

    /// IDL-SC-04: governed recovery works for an investor at the limit.
    function test_IDL_SC_04_RecoveryAllowedAtLimit() public {
        _mintTo(alice, CAP);
        vm.prank(complianceOfficer);
        uint256 id = token.proposeRecovery(alice, alice2);
        vm.warp(block.timestamp + 2 days);
        vm.prank(recoveryAgent);
        token.executeRecovery(id);
        assertEq(token.balanceOf(alice2), CAP);
    }

    /// IDL-SC-05: escrow contracts can be exempted from both limits, but not from eligibility rules.
    function test_IDL_SC_05_ExemptionCoversLimitsOnly() public {
        vm.startPrank(complianceOfficer);
        compliance.setMaxBalancePerWallet(1e6);
        compliance.setLimitExempt(BOB_REF, true);
        vm.stopPrank();
        _mintTo(bob, 100e6);
        assertEq(token.balanceOf(bob), 100e6);
        vm.prank(kycProvider);
        ids.revokeClaim(BOB_REF, 1);
        vm.prank(minter);
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, 1));
        token.mint(bob, 1);
    }

    /// IDL-SC-06: the number of wallets per identity is bounded, and removal keeps the list consistent.
    function test_IDL_SC_06_WalletListBoundedAndConsistent() public {
        uint256 max = ids.MAX_WALLETS_PER_IDENTITY();
        vm.startPrank(registrar);
        for (uint160 i = 2; i < max; ++i) {
            ids.registerIdentity(address(0x1000 + i), ALICE_REF, EXAMPLIA);
        }
        vm.expectRevert(
            abi.encodeWithSelector(IdentityRegistry.IdentityRegistry__TooManyWallets.selector, ALICE_REF)
        );
        ids.registerIdentity(address(0x2000), ALICE_REF, EXAMPLIA);
        ids.removeIdentity(alice);
        vm.stopPrank();
        address[] memory linked = ids.walletsOf(ALICE_REF);
        assertEq(linked.length, max - 1);
        for (uint256 i; i < linked.length; ++i) {
            assertTrue(linked[i] != alice);
            assertEq(ids.identityOf(linked[i]), ALICE_REF);
        }
    }

    /// IDL-SC-F1: whatever the split over two wallets, issuance succeeds exactly when the total fits the limit.
    function testFuzz_IDL_SC_F1_SplitDoesNotMatter(uint256 a, uint256 b) public {
        a = bound(a, 0, CAP);
        b = bound(b, 0, 2 * CAP);
        _mintTo(alice, a);
        if (a + b > CAP) _expectLimit();
        vm.prank(minter);
        token.mint(alice2, b);
        assertLe(token.identityBalanceOf(ALICE_REF), CAP);
    }
}

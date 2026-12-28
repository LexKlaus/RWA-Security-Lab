// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Vm} from "forge-std/Test.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {LifecycleFixture} from "../lifecycle/LifecycleFixture.sol";
import {RedemptionQueue} from "../../src/vault/RedemptionQueue.sol";
import {SeparationOfDuties} from "../../src/governance/SeparationOfDuties.sol";

/// @notice Module 07 - asynchronous redemption (ERC-7540 concepts). Test IDs RED-SC-xx. Controls CTL-15, CTL-16,
///         CTL-17.
contract RedemptionQueueTest is LifecycleFixture {
    uint256 internal constant SHARES = 1_000e6;

    function setUp() public {
        _deployLifecycle();
        _issue(alice, 10_000e6);
        _issue(bob, 10_000e6);
        _fundQueue(5_000_000e6);
        _publishNav(NAV_1);
    }

    function _status(uint256 id) internal view returns (uint8) {
        return uint8(queue.getRequest(id).status);
    }

    function test_RED_SC_01_FullLifecyclePaysOnceAtNav() public {
        uint256 supplyBefore = token.totalSupply();
        vm.startPrank(alice);
        token.approve(address(queue), SHARES);
        vm.expectEmit(true, true, true, true, address(queue));
        emit RedemptionQueue.RedeemRequested(1, alice, alice, SHARES);
        uint256 id = queue.requestRedeem(SHARES, alice);
        vm.stopPrank();
        assertEq(id, 1);
        assertEq(_status(id), uint8(RedemptionQueue.Status.Pending));
        assertEq(token.balanceOf(address(queue)), SHARES);
        assertEq(queue.pendingShares(), SHARES);

        uint256 expected = 985e6; // 1,000 units x NAV 0.985
        vm.expectEmit(true, true, true, true, address(queue));
        emit RedemptionQueue.RedeemApproved(id, expected, NAV_1, uint64(vm.getBlockTimestamp()), settler);
        vm.prank(settler);
        assertEq(queue.approve(id), expected);
        assertEq(_status(id), uint8(RedemptionQueue.Status.Claimable));
        assertEq(token.totalSupply(), supplyBefore - SHARES, "escrowed tokens burned at approval");
        assertEq(queue.reservedAssets(), expected);

        vm.expectEmit(true, true, true, true, address(queue));
        emit RedemptionQueue.RedeemClaimed(id, alice, expected);
        vm.prank(alice);
        queue.claim(id);
        assertEq(cash.balanceOf(alice), expected);
        assertEq(_status(id), uint8(RedemptionQueue.Status.Claimed));
        assertEq(queue.reservedAssets(), 0);
    }

    function test_RED_SC_02_SecondClaimRefused() public {
        uint256 id = _request(alice, SHARES);
        vm.prank(settler);
        queue.approve(id);
        vm.startPrank(alice);
        queue.claim(id);
        vm.expectRevert(
            abi.encodeWithSelector(
                RedemptionQueue.RedemptionQueue__WrongStatus.selector, id, RedemptionQueue.Status.Claimed
            )
        );
        queue.claim(id);
        vm.stopPrank();
        assertEq(cash.balanceOf(alice), 985e6, "paid exactly once");
    }

    function test_RED_SC_03_SecondApprovalRefused() public {
        uint256 id = _request(alice, SHARES);
        vm.startPrank(settler);
        queue.approve(id);
        vm.expectRevert(
            abi.encodeWithSelector(
                RedemptionQueue.RedemptionQueue__WrongStatus.selector, id, RedemptionQueue.Status.Claimable
            )
        );
        queue.approve(id);
        vm.stopPrank();
    }

    function test_RED_SC_04_OnlyReceiverClaims() public {
        vm.startPrank(alice);
        token.approve(address(queue), SHARES);
        uint256 id = queue.requestRedeem(SHARES, aliceNewWallet);
        vm.stopPrank();
        vm.prank(settler);
        queue.approve(id);
        vm.prank(alice);
        vm.expectRevert(
            abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__NotReceiver.selector, id, alice)
        );
        queue.claim(id);
        vm.prank(attacker);
        vm.expectRevert(
            abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__NotReceiver.selector, id, attacker)
        );
        queue.claim(id);
        vm.prank(aliceNewWallet);
        queue.claim(id);
        assertEq(cash.balanceOf(aliceNewWallet), 985e6);
    }

    function test_RED_SC_05_BreakerTrippedKeepsRequestPending() public {
        uint256 id = _request(alice, SHARES);
        vm.warp(vm.getBlockTimestamp() + 1 hours);
        _publishNav(1.3e18); // trips the breaker
        uint8 reason = oracle.BREAKER_TRIPPED();
        vm.prank(settler);
        vm.expectRevert(
            abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__NavUnavailable.selector, reason)
        );
        queue.approve(id);
        assertEq(_status(id), uint8(RedemptionQueue.Status.Pending));
    }

    function test_RED_SC_06_InsufficientLiquidityRefused() public {
        _issue(alice, 10_000_000e6);
        uint256 big = 6_000_000e6; // worth 5.91m cash; queue holds 5m
        uint256 id = _request(alice, big);
        vm.prank(settler);
        vm.expectRevert(
            abi.encodeWithSelector(
                RedemptionQueue.RedemptionQueue__InsufficientLiquidity.selector, 5_910_000e6, 5_000_000e6
            )
        );
        queue.approve(id);
    }

    function test_RED_SC_07_ReservedCashIsNotAvailableTwice() public {
        // Only enough cash for one of two equal requests; the second must not be approved against reserved cash.
        RedemptionQueue q = queue;
        _govern(
            address(q), abi.encodeCall(RedemptionQueue.setDailyCap, (100_000_000e6)), keccak256("red-sc-07")
        );
        _publishNav(NAV_1); // the governance delay made the earlier NAV stale
        uint256 have = cash.balanceOf(address(q));
        _issue(alice, 7_000_000e6);
        uint256 shares = (have * 1e18 / NAV_1) * 6 / 10; // each request worth ~60% of the cash
        uint256 id1 = _request(alice, shares);
        uint256 id2 = _request(alice, shares);
        vm.startPrank(settler);
        uint256 a1 = q.approve(id1);
        vm.expectRevert(
            abi.encodeWithSelector(
                RedemptionQueue.RedemptionQueue__InsufficientLiquidity.selector, a1, have - a1
            )
        );
        q.approve(id2);
        vm.stopPrank();
    }

    function test_RED_SC_08_DailyCapEnforcedAndResetsNextDay() public {
        _issue(alice, 3_000_000e6);
        uint256 id1 = _request(alice, 1_500_000e6); // 1,477,500 cash
        uint256 id2 = _request(alice, 1_000_000e6); //   985,000 cash -> total above the 2m cap
        vm.startPrank(settler);
        queue.approve(id1);
        vm.expectRevert(
            abi.encodeWithSelector(
                RedemptionQueue.RedemptionQueue__DailyCapExceeded.selector, 985_000e6, 522_500e6
            )
        );
        queue.approve(id2);
        vm.stopPrank();

        vm.warp(vm.getBlockTimestamp() + 1 days);
        _publishNav(NAV_1);
        vm.prank(settler);
        queue.approve(id2);
        assertEq(_status(id2), uint8(RedemptionQueue.Status.Claimable));
    }

    function test_RED_SC_09_OwnerCancelsPendingAndGetsTokensBack() public {
        uint256 before = token.balanceOf(alice);
        uint256 id = _request(alice, SHARES);
        vm.prank(bob);
        vm.expectRevert(abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__NotOwner.selector, id, bob));
        queue.cancel(id);
        vm.expectEmit(true, true, true, true, address(queue));
        emit RedemptionQueue.RedeemCancelled(id, alice);
        vm.prank(alice);
        queue.cancel(id);
        assertEq(token.balanceOf(alice), before);
        assertEq(queue.pendingShares(), 0);
        vm.prank(settler);
        vm.expectRevert(
            abi.encodeWithSelector(
                RedemptionQueue.RedemptionQueue__WrongStatus.selector, id, RedemptionQueue.Status.Cancelled
            )
        );
        queue.approve(id);
    }

    function test_RED_SC_10_ApprovedRequestCannotBeCancelled() public {
        uint256 id = _request(alice, SHARES);
        vm.prank(settler);
        queue.approve(id);
        vm.prank(alice);
        vm.expectRevert(
            abi.encodeWithSelector(
                RedemptionQueue.RedemptionQueue__WrongStatus.selector, id, RedemptionQueue.Status.Claimable
            )
        );
        queue.cancel(id);
    }

    function test_RED_SC_11_SettlerRejectReturnsTokens() public {
        uint256 before = token.balanceOf(alice);
        uint256 id = _request(alice, SHARES);
        vm.expectEmit(true, true, true, true, address(queue));
        emit RedemptionQueue.RedeemRejected(id, settler);
        vm.prank(settler);
        queue.reject(id);
        assertEq(token.balanceOf(alice), before);
        assertEq(_status(id), uint8(RedemptionQueue.Status.Rejected));
    }

    function test_RED_SC_12_OnlySettlerApprovesOrRejects() public {
        uint256 id = _request(alice, SHARES);
        bytes32 role = queue.SETTLER_ROLE();
        vm.startPrank(alice);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, alice, role)
        );
        queue.approve(id);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, alice, role)
        );
        queue.reject(id);
        vm.stopPrank();
    }

    function test_RED_SC_13_UnknownAndZeroRequestsRefused() public {
        vm.prank(settler);
        vm.expectRevert(abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__UnknownRequest.selector, 99));
        queue.approve(99);
        vm.prank(alice);
        vm.expectRevert(abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__UnknownRequest.selector, 99));
        queue.claim(99);
        vm.prank(alice);
        vm.expectRevert(RedemptionQueue.RedemptionQueue__ZeroAmount.selector);
        queue.requestRedeem(0, alice);
    }

    function test_RED_SC_14_RequestIdsAreUniqueAndSequential() public {
        uint256 a = _request(alice, 1e6);
        uint256 b_ = _request(bob, 1e6);
        uint256 c_ = _request(alice, 1e6);
        assertEq(a, 1);
        assertEq(b_, 2);
        assertEq(c_, 3);
        assertEq(queue.getRequest(b_).owner, bob);
    }

    function test_RED_SC_15_DustRequestThatPaysNothingRefused() public {
        // 1 base unit at NAV 0.985 is worth 0.985 base units of cash -> rounds down to 0: refused, not paid as 0.
        uint256 id = _request(alice, 1);
        vm.prank(settler);
        vm.expectRevert(abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__NothingToPay.selector, id));
        queue.approve(id);
    }

    function test_RED_SC_16_TokenPauseStopsRequestsAndApprovals() public {
        uint256 id = _request(alice, SHARES);
        vm.prank(pauser);
        token.pause();
        vm.startPrank(alice);
        token.approve(address(queue), SHARES);
        vm.expectRevert(Pausable.EnforcedPause.selector);
        queue.requestRedeem(SHARES, alice);
        vm.stopPrank();
        vm.prank(settler);
        vm.expectRevert(Pausable.EnforcedPause.selector);
        queue.approve(id);
    }

    function test_RED_SC_17_DailyCapOnlyByGovernanceAndSettlerNotAdmin() public {
        bytes32 adminRole = queue.DEFAULT_ADMIN_ROLE();
        bytes32 settlerRole = queue.SETTLER_ROLE();
        vm.prank(settler);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, settler, adminRole
            )
        );
        queue.setDailyCap(type(uint256).max);
        vm.prank(address(timelock));
        vm.expectRevert(
            abi.encodeWithSelector(
                SeparationOfDuties.SeparationOfDuties__ConflictingRole.selector,
                address(timelock),
                settlerRole,
                adminRole
            )
        );
        queue.grantRole(settlerRole, address(timelock));
        _govern(
            address(queue), abi.encodeCall(RedemptionQueue.setDailyCap, (5_000_000e6)), keccak256("red-sc-17")
        );
        assertEq(queue.dailyCap(), 5_000_000e6);
    }

    function test_RED_SC_18_EveryTransitionIsAnEvent() public {
        vm.recordLogs();
        uint256 id = _request(alice, SHARES);
        uint256 id2 = _request(bob, SHARES);
        vm.prank(settler);
        queue.approve(id);
        vm.prank(alice);
        queue.claim(id);
        vm.prank(bob);
        queue.cancel(id2);
        Vm.Log[] memory logs = vm.getRecordedLogs();
        assertEq(_logsWithTopic(logs, address(queue), RedemptionQueue.RedeemRequested.selector), 2);
        assertEq(_logsWithTopic(logs, address(queue), RedemptionQueue.RedeemApproved.selector), 1);
        assertEq(_logsWithTopic(logs, address(queue), RedemptionQueue.RedeemClaimed.selector), 1);
        assertEq(_logsWithTopic(logs, address(queue), RedemptionQueue.RedeemCancelled.selector), 1);
    }

    function testFuzz_RED_SC_F1_PayoutNeverExceedsValueAtNav(uint256 shares, uint256 nav) public {
        shares = bound(shares, 2, 10_000e6);
        nav = bound(nav, 0.94e18, 1.03e18); // within 5% of the current NAV
        vm.warp(vm.getBlockTimestamp() + 1);
        _publishNav(nav);
        uint256 id = _request(alice, shares);
        vm.prank(settler);
        try queue.approve(id) returns (uint256 assets) {
            assertLe(assets * 1e18, shares * nav, "rounds down: never pays more than shares x NAV");
            assertGt((assets + 1) * 1e18, shares * nav, "and at most one base unit less");
        } catch {
            assertLt(shares * nav, 1e18, "only a zero payout is refused");
        }
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {LifecycleFixture} from "../lifecycle/LifecycleFixture.sol";
import {HashTimeLockEscrow} from "../../src/bridge/HashTimeLockEscrow.sol";

/// @notice Module 08 - cross-chain delivery versus payment with two hash-time-locked escrows (CTL-39).
///         Bond leg on chain A (RWAToken), cash leg on chain B (LabCash). Test IDs DVP-SC-xx.
contract HashTimeLockDvPTest is LifecycleFixture {
    bytes32 internal constant SECRET = keccak256("dvp-secret:trade-0001");
    bytes32 internal hashlock = keccak256(abi.encodePacked(SECRET));
    uint256 internal constant BOND = 50_000e6;
    uint256 internal constant PRICE = 49_250e6;

    address internal seller; // holds the bond on A, wants cash on B
    address internal buyer; // holds cash on B, wants the bond on A

    function setUp() public {
        _deployLifecycle();
        seller = alice;
        buyer = bob;
        _issue(seller, BOND);
        vm.chainId(CHAIN_B);
        vm.prank(cashAgent);
        b.cash.mint(buyer, PRICE);
        vm.chainId(CHAIN_A);
    }

    function _lockBond(uint64 timeout) internal returns (bytes32 id) {
        vm.chainId(CHAIN_A);
        vm.startPrank(seller);
        token.approve(address(htlcA), BOND);
        id = htlcA.lock(address(token), BOND, buyer, hashlock, timeout);
        vm.stopPrank();
    }

    function _lockCash(uint64 timeout) internal returns (bytes32 id) {
        vm.chainId(CHAIN_B);
        vm.startPrank(buyer);
        b.cash.approve(address(b.htlc), PRICE);
        id = b.htlc.lock(address(b.cash), PRICE, seller, hashlock, timeout);
        vm.stopPrank();
        vm.chainId(CHAIN_A);
    }

    function test_DVP_SC_01_BothLegsSettleWithTheSameSecret() public {
        uint64 t0 = uint64(vm.getBlockTimestamp());
        bytes32 bondLock = _lockBond(t0 + 48 hours);
        bytes32 cashLock = _lockCash(t0 + 24 hours);

        // Seller claims the cash on B, revealing the secret on chain B.
        vm.chainId(CHAIN_B);
        vm.expectEmit(true, false, false, true, address(b.htlc));
        emit HashTimeLockEscrow.Claimed(cashLock, SECRET);
        b.htlc.claim(cashLock, SECRET);
        assertEq(b.cash.balanceOf(seller), PRICE);

        // Anyone (here the buyer) uses the revealed secret on A; the bond goes to the buyer, not the caller.
        vm.chainId(CHAIN_A);
        vm.prank(buyer);
        htlcA.claim(bondLock, SECRET);
        assertEq(token.balanceOf(buyer), BOND);
        assertEq(uint8(htlcA.getLock(bondLock).state), uint8(HashTimeLockEscrow.State.Claimed));
    }

    function test_DVP_SC_02_WrongSecretRefused() public {
        bytes32 bondLock = _lockBond(uint64(vm.getBlockTimestamp()) + 48 hours);
        vm.expectRevert(
            abi.encodeWithSelector(HashTimeLockEscrow.HashTimeLockEscrow__WrongSecret.selector, bondLock)
        );
        htlcA.claim(bondLock, keccak256("guess"));
    }

    function test_DVP_SC_03_NoSecretMeansBothLegsRefund() public {
        uint64 t0 = uint64(vm.getBlockTimestamp());
        bytes32 bondLock = _lockBond(t0 + 48 hours);
        bytes32 cashLock = _lockCash(t0 + 24 hours);

        vm.expectRevert(
            abi.encodeWithSelector(
                HashTimeLockEscrow.HashTimeLockEscrow__NotExpired.selector, bondLock, t0 + 48 hours
            )
        );
        htlcA.refund(bondLock);

        vm.warp(t0 + 48 hours);
        vm.chainId(CHAIN_B);
        b.htlc.refund(cashLock);
        assertEq(b.cash.balanceOf(buyer), PRICE);
        vm.chainId(CHAIN_A);
        htlcA.refund(bondLock);
        assertEq(token.balanceOf(seller), BOND, "neither leg final: both refunded");
    }

    function test_DVP_SC_04_ClaimAfterTimeoutRefused() public {
        uint64 t0 = uint64(vm.getBlockTimestamp());
        bytes32 cashLock = _lockCash(t0 + 24 hours);
        vm.warp(t0 + 24 hours);
        vm.chainId(CHAIN_B);
        vm.expectRevert(
            abi.encodeWithSelector(
                HashTimeLockEscrow.HashTimeLockEscrow__Expired.selector, cashLock, t0 + 24 hours
            )
        );
        b.htlc.claim(cashLock, SECRET);
    }

    function test_DVP_SC_05_EachLegSettlesOnce() public {
        uint64 t0 = uint64(vm.getBlockTimestamp());
        bytes32 bondLock = _lockBond(t0 + 48 hours);
        htlcA.claim(bondLock, SECRET);
        vm.expectRevert(
            abi.encodeWithSelector(
                HashTimeLockEscrow.HashTimeLockEscrow__NotLocked.selector,
                bondLock,
                HashTimeLockEscrow.State.Claimed
            )
        );
        htlcA.claim(bondLock, SECRET);
        vm.warp(t0 + 48 hours);
        vm.expectRevert(
            abi.encodeWithSelector(
                HashTimeLockEscrow.HashTimeLockEscrow__NotLocked.selector,
                bondLock,
                HashTimeLockEscrow.State.Claimed
            )
        );
        htlcA.refund(bondLock);
    }

    function test_DVP_SC_06_TimeoutsOutsideWindowRefused() public {
        uint64 t0 = uint64(vm.getBlockTimestamp());
        vm.startPrank(seller);
        token.approve(address(htlcA), BOND);
        vm.expectRevert(
            abi.encodeWithSelector(
                HashTimeLockEscrow.HashTimeLockEscrow__BadTimeout.selector, t0 + 59 minutes
            )
        );
        htlcA.lock(address(token), BOND, buyer, hashlock, t0 + 59 minutes);
        vm.expectRevert(
            abi.encodeWithSelector(HashTimeLockEscrow.HashTimeLockEscrow__BadTimeout.selector, t0 + 8 days)
        );
        htlcA.lock(address(token), BOND, buyer, hashlock, t0 + 8 days);
        vm.stopPrank();
    }

    /// @dev The residual timing risk, shown rather than hidden: if the seller reveals late and the buyer misses
    ///      the bond leg's timeout, the seller ends with both legs. The DvP coordinator's margin check exists
    ///      for this (backend/app/services/dvp.py, DVP-PY tests).
    function test_DVP_SC_07_LateRevealWithoutMarginFavoursTheSeller() public {
        uint64 t0 = uint64(vm.getBlockTimestamp());
        // Bad plan: the cash leg expires AFTER the bond leg.
        bytes32 bondLock = _lockBond(t0 + 2 hours);
        bytes32 cashLock = _lockCash(t0 + 3 hours);
        vm.warp(t0 + 2 hours);
        htlcA.refund(bondLock); // seller takes the bond back...
        vm.chainId(CHAIN_B);
        b.htlc.claim(cashLock, SECRET); // ...and still claims the cash before its later timeout
        assertEq(b.cash.balanceOf(seller), PRICE);
        vm.chainId(CHAIN_A);
        assertEq(
            token.balanceOf(seller), BOND, "seller holds both legs: the plan, not the contract, was unsafe"
        );
    }

    function test_DVP_SC_08_LockIdsAreUnique() public {
        uint64 t = uint64(vm.getBlockTimestamp()) + 48 hours;
        _issue(seller, BOND);
        bytes32 id1 = _lockBond(t);
        bytes32 id2 = _lockBond(t);
        assertTrue(id1 != id2, "identical terms still get distinct ids");
    }
}

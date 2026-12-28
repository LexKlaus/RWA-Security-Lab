// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Vm} from "forge-std/Test.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {LifecycleFixture} from "../lifecycle/LifecycleFixture.sol";
import {NavOracle} from "../../src/oracle/NavOracle.sol";
import {SeparationOfDuties} from "../../src/governance/SeparationOfDuties.sol";
import {RedemptionQueue} from "../../src/vault/RedemptionQueue.sol";

/// @notice Module 06 - NAV oracle: freshness, bounds, deviation circuit breaker, decimals, safe state.
///         Test IDs ORA-SC-xx (README section 9). Controls CTL-14, CTL-15.
contract NavOracleTest is LifecycleFixture {
    function setUp() public {
        _deployLifecycle();
    }

    function _pub(uint256 price, uint8 dec, uint64 asOf) internal returns (bool) {
        navRound += 1;
        vm.prank(oracleOperator);
        return oracle.publish(navRound, price, dec, asOf);
    }

    function _now() internal view returns (uint64) {
        return uint64(vm.getBlockTimestamp());
    }

    function test_ORA_SC_01_ValidNavAcceptedAndUsable() public {
        (bool ok,,, uint8 reason) = oracle.tryPrice();
        assertFalse(ok);
        assertEq(reason, oracle.NO_PRICE());

        vm.expectEmit(true, true, true, true, address(oracle));
        emit NavOracle.NavAccepted(1, NAV_1, _now(), oracleOperator);
        assertTrue(_publishNav(NAV_1));
        uint256 p;
        uint64 asOf;
        (ok, p, asOf, reason) = oracle.tryPrice();
        assertTrue(ok);
        assertEq(p, NAV_1);
        assertEq(asOf, _now());
        assertEq(reason, oracle.OK());
    }

    function test_ORA_SC_02_DecimalsNormalisedTo18() public {
        // A feed-style 8-decimal value 0.98500000 must become 0.985e18.
        assertTrue(_pub(98_500_000, 8, _now()));
        assertEq(oracle.latestRound().price18, 0.985e18);
        vm.warp(vm.getBlockTimestamp() + 1);
        // 6-decimal input, same NAV within the deviation limit.
        assertTrue(_pub(986_000, 6, _now()));
        assertEq(oracle.latestRound().price18, 0.986e18);
    }

    function test_ORA_SC_03_MoreThan18DecimalsRefused() public {
        navRound += 1;
        vm.prank(oracleOperator);
        vm.expectRevert(abi.encodeWithSelector(NavOracle.NavOracle__UnsupportedDecimals.selector, 19));
        oracle.publish(navRound, 985e16, 19, _now());
    }

    function test_ORA_SC_04_RoundsMustBeSequential() public {
        _publishNav(NAV_1);
        vm.warp(vm.getBlockTimestamp() + 1);
        vm.prank(oracleOperator);
        vm.expectRevert(abi.encodeWithSelector(NavOracle.NavOracle__UnexpectedRound.selector, 2, 3));
        oracle.publish(3, NAV_1, 18, _now());
        vm.prank(oracleOperator);
        vm.expectRevert(abi.encodeWithSelector(NavOracle.NavOracle__UnexpectedRound.selector, 2, 1));
        oracle.publish(1, NAV_1, 18, _now());
    }

    function test_ORA_SC_05_FutureOlderAndTooOldRefused() public {
        _publishNav(NAV_1);
        uint64 t = _now();
        vm.prank(oracleOperator);
        vm.expectRevert(abi.encodeWithSelector(NavOracle.NavOracle__FutureDated.selector, t + 1, t));
        oracle.publish(2, NAV_1, 18, t + 1);
        vm.prank(oracleOperator);
        vm.expectRevert(abi.encodeWithSelector(NavOracle.NavOracle__NotNewer.selector, t, t));
        oracle.publish(2, NAV_1, 18, t);

        vm.warp(t + 3 days);
        uint64 old = t + 1; // newer than the last round but older than maxStaleness (1 day)
        vm.prank(oracleOperator);
        vm.expectRevert(
            abi.encodeWithSelector(
                NavOracle.NavOracle__TooOld.selector, old, uint256(t + 3 days), uint64(1 days)
            )
        );
        oracle.publish(2, NAV_1, 18, old);
    }

    function test_ORA_SC_06_OutOfBoundsRefused() public {
        navRound = 1;
        vm.startPrank(oracleOperator);
        vm.expectRevert(
            abi.encodeWithSelector(NavOracle.NavOracle__OutOfBounds.selector, 0.49e18, 0.5e18, 1.5e18)
        );
        oracle.publish(1, 0.49e18, 18, _now());
        // Fat-finger: 985 instead of 0.985 (the decimal point lost) is far above the bound.
        vm.expectRevert(
            abi.encodeWithSelector(NavOracle.NavOracle__OutOfBounds.selector, 985e18, 0.5e18, 1.5e18)
        );
        oracle.publish(1, 985, 0, _now());
        vm.stopPrank();
    }

    function test_ORA_SC_07_DeviationTripsBreakerWithoutAcceptingTheUpdate() public {
        _publishNav(NAV_1);
        vm.warp(vm.getBlockTimestamp() + 1 hours);
        uint256 jump = 1.1e18; // +11.7% against 0.985 > 5% limit
        vm.expectEmit(true, true, true, true, address(oracle));
        emit NavOracle.CircuitBreakerTripped(2, jump, NAV_1, oracle.deviationBps(NAV_1, jump), oracleOperator);
        assertFalse(_publishNav(jump));
        assertTrue(oracle.breakerTripped());
        assertEq(oracle.latestRound().price18, NAV_1, "rejected NAV not stored");
        (bool ok,,, uint8 reason) = oracle.tryPrice();
        assertFalse(ok);
        assertEq(reason, oracle.BREAKER_TRIPPED());
        // While tripped, the operator cannot publish its way out.
        vm.prank(oracleOperator);
        vm.expectRevert(NavOracle.NavOracle__BreakerTripped.selector);
        oracle.publish(3, NAV_1, 18, _now());
    }

    function test_ORA_SC_08_DeviationAtLimitAccepted() public {
        _publishNav(1e18);
        vm.warp(vm.getBlockTimestamp() + 1);
        assertTrue(_publishNav(1.05e18)); // exactly 500 bps
        vm.warp(vm.getBlockTimestamp() + 1);
        assertFalse(_publishNav(1.05e18 * 10_501 / 10_000 + 1)); // just above 500 bps
    }

    function test_ORA_SC_09_StaleNavNotUsable() public {
        _publishNav(NAV_1);
        vm.warp(vm.getBlockTimestamp() + 1 days);
        (bool ok,,,) = oracle.tryPrice();
        assertTrue(ok, "exactly maxStaleness old is still usable");
        vm.warp(vm.getBlockTimestamp() + 1);
        uint8 reason;
        (ok,,, reason) = oracle.tryPrice();
        assertFalse(ok);
        assertEq(reason, oracle.STALE());
        vm.expectRevert(abi.encodeWithSelector(NavOracle.NavOracle__NoUsablePrice.selector, oracle.STALE()));
        oracle.requirePrice();
    }

    function test_ORA_SC_10_OnlyGovernanceResetsBreakerWithConfirmedNav() public {
        _publishNav(NAV_1);
        vm.warp(vm.getBlockTimestamp() + 1 hours);
        _publishNav(1.2e18);
        assertTrue(oracle.breakerTripped());

        bytes32 adminRole = oracle.DEFAULT_ADMIN_ROLE();
        vm.prank(oracleOperator);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, oracleOperator, adminRole
            )
        );
        oracle.resetCircuitBreaker(0.99e18, _now());

        // Governance: quorum schedules, 2-day delay. The confirmed NAV must be fresh when executed, so it is
        // dated at execution time; a value dated at scheduling time would be stale by then and refused.
        uint64 execTime = uint64(vm.getBlockTimestamp() + MIN_DELAY);
        bytes memory data = abi.encodeCall(NavOracle.resetCircuitBreaker, (0.99e18, execTime));
        _govern(address(oracle), data, keccak256("ora-sc-10"));
        assertFalse(oracle.breakerTripped());
        assertEq(oracle.latestRound().price18, 0.99e18);
        (bool ok, uint256 p,,) = oracle.tryPrice();
        assertTrue(ok);
        assertEq(p, 0.99e18);
        // Publishing resumes; the rejected round number was not consumed, so the next round is 2 again.
        navRound = oracle.latestRound().roundId;
        assertEq(navRound, 1);
        vm.warp(vm.getBlockTimestamp() + 1);
        assertTrue(_publishNav(1e18));
    }

    function test_ORA_SC_11_ResetRefusesOutOfBoundsOrStaleNav() public {
        _publishNav(NAV_1);
        vm.startPrank(address(timelock));
        vm.expectRevert(
            abi.encodeWithSelector(NavOracle.NavOracle__OutOfBounds.selector, 2e18, 0.5e18, 1.5e18)
        );
        oracle.resetCircuitBreaker(2e18, _now());
        vm.warp(vm.getBlockTimestamp() + 2 days);
        uint64 t = _now() - 2 days;
        vm.expectRevert(
            abi.encodeWithSelector(NavOracle.NavOracle__TooOld.selector, t, uint256(_now()), uint64(1 days))
        );
        oracle.resetCircuitBreaker(NAV_1, t);
        vm.stopPrank();
    }

    function test_ORA_SC_12_OnlyOperatorPublishesAndOnlyGovernanceConfigures() public {
        bytes32 opRole = oracle.ORACLE_OPERATOR_ROLE();
        bytes32 adminRole = oracle.DEFAULT_ADMIN_ROLE();
        vm.prank(attacker);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, attacker, opRole)
        );
        oracle.publish(1, NAV_1, 18, _now());
        vm.prank(oracleOperator);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, oracleOperator, adminRole
            )
        );
        oracle.setConfig(0.1e18, 10e18, 5000, 7 days);
    }

    function test_ORA_SC_13_OperatorCannotBeAdmin() public {
        bytes32 adminRole = oracle.DEFAULT_ADMIN_ROLE();
        bytes32 opRole = oracle.ORACLE_OPERATOR_ROLE();
        vm.prank(address(timelock));
        vm.expectRevert(
            abi.encodeWithSelector(
                SeparationOfDuties.SeparationOfDuties__ConflictingRole.selector,
                oracleOperator,
                adminRole,
                opRole
            )
        );
        oracle.grantRole(adminRole, oracleOperator);
    }

    function test_ORA_SC_14_InvalidConfigRefused() public {
        vm.startPrank(address(timelock));
        vm.expectRevert(NavOracle.NavOracle__InvalidConfig.selector);
        oracle.setConfig(0, 1e18, 500, 1 days);
        vm.expectRevert(NavOracle.NavOracle__InvalidConfig.selector);
        oracle.setConfig(1e18, 1e18, 500, 1 days);
        vm.expectRevert(NavOracle.NavOracle__InvalidConfig.selector);
        oracle.setConfig(0.5e18, 1.5e18, 0, 1 days);
        vm.expectRevert(NavOracle.NavOracle__InvalidConfig.selector);
        oracle.setConfig(0.5e18, 1.5e18, 5001, 1 days);
        vm.expectRevert(NavOracle.NavOracle__InvalidConfig.selector);
        oracle.setConfig(0.5e18, 1.5e18, 500, 59 minutes);
        vm.expectRevert(NavOracle.NavOracle__InvalidConfig.selector);
        oracle.setConfig(0.5e18, 1.5e18, 500, 8 days);
        vm.stopPrank();
    }

    /// @dev Safe state (CTL-15): with no usable NAV a redemption cannot be priced; it stays Pending.
    function test_ORA_SC_15_SafeStateKeepsRedemptionPending() public {
        _issue(alice, 1_000e6);
        _fundQueue(10_000e6);
        uint256 id = _request(alice, 1_000e6);
        uint8 noPrice = oracle.NO_PRICE();
        uint8 stale = oracle.STALE();

        vm.prank(settler);
        vm.expectRevert(
            abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__NavUnavailable.selector, noPrice)
        );
        queue.approve(id);

        _publishNav(NAV_1);
        vm.warp(vm.getBlockTimestamp() + 1 days + 1);
        vm.prank(settler);
        vm.expectRevert(
            abi.encodeWithSelector(RedemptionQueue.RedemptionQueue__NavUnavailable.selector, stale)
        );
        queue.approve(id);
        assertEq(uint8(queue.getRequest(id).status), uint8(RedemptionQueue.Status.Pending));
        assertEq(token.balanceOf(address(queue)), 1_000e6, "tokens still escrowed, nothing burned");
    }

    function testFuzz_ORA_SC_F1_AcceptedNavAlwaysWithinBoundsAndDeviation(uint256 p1, uint256 p2) public {
        p1 = bound(p1, 0.5e18, 1.5e18);
        p2 = bound(p2, 0, 3e18);
        assertTrue(_publishNav(p1));
        vm.warp(vm.getBlockTimestamp() + 1);
        navRound += 1;
        vm.prank(oracleOperator);
        try oracle.publish(navRound, p2, 18, _now()) returns (bool accepted) {
            NavOracle.Round memory r = oracle.latestRound();
            assertGe(r.price18, oracle.minPrice18());
            assertLe(r.price18, oracle.maxPrice18());
            if (accepted) {
                assertEq(r.price18, p2);
                assertLe(oracle.deviationBps(p1, p2), oracle.maxDeviationBps());
            } else {
                assertEq(r.price18, p1, "a tripping NAV is never stored");
                assertTrue(oracle.breakerTripped());
            }
        } catch {
            assertTrue(p2 < 0.5e18 || p2 > 1.5e18, "only out-of-bounds values revert here");
        }
    }

    function test_ORA_SC_16_EveryAcceptedRoundIsAnEvent() public {
        vm.recordLogs();
        _publishNav(NAV_1);
        vm.warp(vm.getBlockTimestamp() + 1);
        _publishNav(0.99e18);
        Vm.Log[] memory logs = vm.getRecordedLogs();
        assertEq(_logsWithTopic(logs, address(oracle), NavOracle.NavAccepted.selector), 2);
    }
}

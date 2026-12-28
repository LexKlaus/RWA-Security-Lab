// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {Decimals} from "../../src/oracle/Decimals.sol";

contract DecimalsHarness {
    function rescale(uint256 v, uint8 f, uint8 t, bool up) external pure returns (uint256) {
        return Decimals.rescale(v, f, t, up);
    }

    function valueAt(uint256 a, uint8 ad, uint256 p, uint8 od, bool up) external pure returns (uint256) {
        return Decimals.valueAt(a, ad, p, od, up);
    }
}

/// @notice Module 06 - decimal normalisation (CTL-14, SR-16, TM-024). Test IDs DEC-SC-xx.
contract DecimalsTest is Test {
    DecimalsHarness internal h = new DecimalsHarness();

    function test_DEC_SC_01_RescaleUpAndDownWithExplicitRounding() public view {
        assertEq(h.rescale(98_500_000, 8, 18, false), 0.985e18);
        assertEq(h.rescale(0.985e18, 18, 6, false), 985_000);
        assertEq(h.rescale(1, 18, 6, false), 0, "down: dust is dropped");
        assertEq(h.rescale(1, 18, 6, true), 1, "up: dust rounds to one unit");
        assertEq(h.rescale(42, 6, 6, true), 42);
    }

    function test_DEC_SC_02_TooManyDecimalsRefused() public {
        vm.expectRevert(abi.encodeWithSelector(Decimals.Decimals__TooManyDecimals.selector, 37));
        h.rescale(1, 37, 18, false);
        vm.expectRevert(abi.encodeWithSelector(Decimals.Decimals__TooManyDecimals.selector, 37));
        h.valueAt(1, 6, 1e18, 37, false);
    }

    function test_DEC_SC_03_ValueAtPaysDownAndChargesUp() public view {
        // 1,000.000001 tokens (6 dec) at NAV 0.985 -> 985.000000985 cash: payout 985.000000, charge 985.000001
        uint256 amount = 1_000_000_001;
        assertEq(h.valueAt(amount, 6, 0.985e18, 6, false), 985_000_000);
        assertEq(h.valueAt(amount, 6, 0.985e18, 6, true), 985_000_001);
    }

    /// @dev TM-024: the naive formula `amount * price` with an 8-decimal feed price and 6-decimal tokens
    ///      overpays by a factor of 10^8; the normalised path is exact.
    function test_DEC_SC_04_NaiveDecimalMixMispricesByOrdersOfMagnitude() public view {
        uint256 tokens = 1_000e6; // 1,000 units
        uint256 feedPrice8 = 98_500_000; // 0.985 with 8 decimals
        uint256 naive = tokens * feedPrice8; // treats the price as an integer
        uint256 correct = h.valueAt(tokens, 6, h.rescale(feedPrice8, 8, 18, false), 6, false);
        assertEq(correct, 985e6);
        assertEq(naive / correct, 1e8, "naive payout is 100,000,000 times too large");
    }

    function testFuzz_DEC_SC_F1_RoundTripNeverCreatesValue(uint256 v, uint8 f, uint8 t) public view {
        f = uint8(bound(f, 0, 18));
        t = uint8(bound(t, 0, 18));
        v = bound(v, 0, type(uint128).max);
        uint256 there = h.rescale(v, f, t, false);
        uint256 back = h.rescale(there, t, f, false);
        assertLe(back, v, "down-rounded round trip never exceeds the original");
    }

    function testFuzz_DEC_SC_F2_PayoutNeverExceedsCharge(uint256 amount, uint256 price) public view {
        amount = bound(amount, 0, 1e30);
        price = bound(price, 0, 1e24);
        uint256 down = h.valueAt(amount, 6, price, 6, false);
        uint256 up = h.valueAt(amount, 6, price, 6, true);
        assertLe(down, up);
        assertLe(up - down, 1);
    }
}

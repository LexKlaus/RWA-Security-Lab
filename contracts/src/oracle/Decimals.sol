// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Math} from "@openzeppelin/contracts/utils/math/Math.sol";

/// @title Decimals
/// @notice Explicit decimal normalisation for prices and amounts (control CTL-14, requirement SR-16, Module 06).
/// @dev    Every value that crosses a precision boundary goes through `rescale`, and every caller states the
///         rounding direction. Rounding is chosen so that the lab never pays out more than it owes: payouts round
///         DOWN, amounts the investor must provide round UP.
///         Educational code: not audited, holds no real value.
library Decimals {
    /// @dev The lab's internal price precision: prices are 18-decimal fixed point "cash units per token unit".
    uint8 internal constant PRICE_DECIMALS = 18;
    /// @dev Larger exponents are refused instead of risking overflow or meaningless precision.
    uint8 internal constant MAX_DECIMALS = 36;

    error Decimals__TooManyDecimals(uint8 decimals);

    /// @notice Convert `value` from `fromDecimals` to `toDecimals` precision.
    /// @param  roundUp Only relevant when precision is lost (toDecimals < fromDecimals).
    function rescale(uint256 value, uint8 fromDecimals, uint8 toDecimals, bool roundUp)
        internal
        pure
        returns (uint256)
    {
        if (fromDecimals > MAX_DECIMALS) revert Decimals__TooManyDecimals(fromDecimals);
        if (toDecimals > MAX_DECIMALS) revert Decimals__TooManyDecimals(toDecimals);
        if (fromDecimals == toDecimals) return value;
        if (toDecimals > fromDecimals) return value * 10 ** (toDecimals - fromDecimals);
        uint256 factor = 10 ** (fromDecimals - toDecimals);
        return roundUp ? Math.ceilDiv(value, factor) : value / factor;
    }

    /// @notice Value of `amount` (in `amountDecimals`) at `price18` (18-decimal price), expressed in
    ///         `outDecimals`. Uses full-precision mulDiv so intermediate products cannot overflow.
    function valueAt(uint256 amount, uint8 amountDecimals, uint256 price18, uint8 outDecimals, bool roundUp)
        internal
        pure
        returns (uint256)
    {
        if (amountDecimals > MAX_DECIMALS) revert Decimals__TooManyDecimals(amountDecimals);
        if (outDecimals > MAX_DECIMALS) revert Decimals__TooManyDecimals(outDecimals);
        // amount * price18 / 10^(amountDecimals + 18 - outDecimals), done as one mulDiv with a scaled divisor
        // when outDecimals <= amountDecimals + 18 (always true for the lab's 6-decimal tokens).
        uint256 exp = uint256(amountDecimals) + PRICE_DECIMALS;
        Math.Rounding r = roundUp ? Math.Rounding.Ceil : Math.Rounding.Floor;
        if (outDecimals <= exp) {
            return Math.mulDiv(amount, price18, 10 ** (exp - outDecimals), r);
        }
        return amount * price18 * 10 ** (outDecimals - exp);
    }
}

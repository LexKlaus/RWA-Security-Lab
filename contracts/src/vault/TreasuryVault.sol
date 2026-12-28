// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import {ERC4626} from "@openzeppelin/contracts/token/ERC20/extensions/ERC4626.sol";
import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @title TreasuryVault
/// @notice ERC-4626 vault over simulated cash: the issuer's (fictional) liquidity providers deposit cash and
///         receive shares (Module 07, threat TM-027).
/// @dev    Control CTL-18 / TM-027: OpenZeppelin's ERC4626 with a decimals offset of 6. The offset adds virtual
///         shares and assets, so in the classic first-depositor "donation" (inflation) attack the victim is not
///         diluted and the attacker loses about half of what it donates to the virtual shares (VLT-SC-02), and
///         rounding always favours the vault (deposits
///         and redemptions round down for the user, mints and withdrawals round up). The naive comparison vault
///         is in test/vault/NaiveShareVault.sol and is never deployable outside tests.
///         Educational code: not audited, holds no real value.
contract TreasuryVault is ERC4626, LabNetworkGuard {
    uint8 public constant DECIMALS_OFFSET = 6;

    constructor(IERC20 cash) ERC20("Lab Treasury Liquidity Shares", "sTLS") ERC4626(cash) {}

    function _decimalsOffset() internal pure override returns (uint8) {
        return DECIMALS_OFFSET;
    }
}

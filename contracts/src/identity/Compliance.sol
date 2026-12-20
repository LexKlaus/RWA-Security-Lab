// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";
import {IdentityRegistry} from "./IdentityRegistry.sol";

/// @title Compliance
/// @notice Transfer rules for the permissioned token (control CTL-09, Module 03): identity verification of both
///         parties, blocked jurisdictions and a per-wallet holding limit. The token calls `check` from its single
///         balance-update hook, so mint, transfer and transferFrom all pass through the same rules.
/// @dev    Reason codes are returned rather than reverting so that wallets and the API can explain a refusal
///         before a transaction is sent. Educational code: not audited, holds no real value.
contract Compliance is AccessControl, LabNetworkGuard {
    bytes32 public constant COMPLIANCE_ADMIN_ROLE = keccak256("COMPLIANCE_ADMIN_ROLE");

    uint8 public constant OK = 0;
    uint8 public constant RECEIVER_NOT_VERIFIED = 1;
    uint8 public constant SENDER_NOT_VERIFIED = 2;
    uint8 public constant RECEIVER_COUNTRY_BLOCKED = 3;
    uint8 public constant SENDER_COUNTRY_BLOCKED = 4;
    uint8 public constant HOLDING_LIMIT_EXCEEDED = 5;

    IdentityRegistry public immutable identityRegistry;

    mapping(uint16 country => bool) public countryBlocked;
    /// @dev Maximum balance a single wallet may reach through a mint or transfer; 0 = no limit.
    uint256 public maxBalancePerWallet;

    event CountryBlockSet(uint16 indexed country, bool blocked);
    event MaxBalancePerWalletSet(uint256 maxBalance);

    error Compliance__ZeroAddress();

    constructor(address admin, IdentityRegistry registry) {
        if (admin == address(0) || address(registry) == address(0)) revert Compliance__ZeroAddress();
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(COMPLIANCE_ADMIN_ROLE, admin);
        identityRegistry = registry;
    }

    function setCountryBlocked(uint16 country, bool blocked) external onlyRole(COMPLIANCE_ADMIN_ROLE) {
        countryBlocked[country] = blocked;
        emit CountryBlockSet(country, blocked);
    }

    function setMaxBalancePerWallet(uint256 maxBalance) external onlyRole(COMPLIANCE_ADMIN_ROLE) {
        maxBalancePerWallet = maxBalance;
        emit MaxBalancePerWalletSet(maxBalance);
    }

    /// @notice Rules for a balance change towards `to`. `from == address(0)` means issuance (or a governed
    ///         recovery), where the sender side is not checked. Burns (`to == address(0)`) are not checked here.
    /// @param  toBalanceAfter The receiver's balance if the change went through.
    function check(address from, address to, uint256, uint256 toBalanceAfter)
        external
        view
        returns (bool ok, uint8 reason)
    {
        IdentityRegistry reg = identityRegistry;
        if (!reg.isVerified(to)) return (false, RECEIVER_NOT_VERIFIED);
        if (countryBlocked[reg.countryOf(to)]) return (false, RECEIVER_COUNTRY_BLOCKED);
        if (from != address(0)) {
            if (!reg.isVerified(from)) return (false, SENDER_NOT_VERIFIED);
            if (countryBlocked[reg.countryOf(from)]) return (false, SENDER_COUNTRY_BLOCKED);
        }
        uint256 cap = maxBalancePerWallet;
        if (cap != 0 && toBalanceAfter > cap) return (false, HOLDING_LIMIT_EXCEEDED);
        return (true, OK);
    }
}

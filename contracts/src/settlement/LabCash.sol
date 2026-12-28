// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @title LabCash
/// @notice SIMULATED cash token used as the payment leg in the lab (redemption payouts, DvP). It is not a
///         stablecoin and represents no money: a simulated cash agent mints it on the local chain.
/// @dev    6 decimals, like the lab's RWAToken, so one unit of face value maps to one cash unit at NAV 1.0.
///         Educational code: not audited, holds no real value.
contract LabCash is ERC20, AccessControl, LabNetworkGuard {
    bytes32 public constant CASH_ISSUER_ROLE = keccak256("CASH_ISSUER_ROLE");

    error LabCash__ZeroAddress();

    constructor(address admin, address issuer) ERC20("Simulated Lab Cash", "sCASH") {
        if (admin == address(0) || issuer == address(0)) revert LabCash__ZeroAddress();
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(CASH_ISSUER_ROLE, issuer);
    }

    function decimals() public pure override returns (uint8) {
        return 6;
    }

    function mint(address to, uint256 amount) external onlyRole(CASH_ISSUER_ROLE) {
        _mint(to, amount);
    }
}

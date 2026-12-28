// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {SeparationOfDuties} from "../governance/SeparationOfDuties.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @title BridgedRWAToken
/// @notice Representation of the SIMULATED bond token on lab chain B, minted only against tokens locked on
///         chain A and burned when they return (Module 08).
/// @dev    * Only the bridge endpoint (BRIDGE_ROLE) mints and burns; it can only burn from the account that asks
///           to bridge back (enforced in BridgeEndpoint).
///         * Permissioning does not stop at the bridge: chain B has no identity registry in the lab, so holders
///           must be on a compliance allow-list kept by the compliance role (a simplification of carrying
///           identity claims across chains, see Module 08 README, residual risks).
///         * CTL-02: the bridge cannot also administer roles or the allow-list.
///         Educational code: not audited, holds no real value.
contract BridgedRWAToken is ERC20, SeparationOfDuties, Pausable, LabNetworkGuard {
    bytes32 public constant BRIDGE_ROLE = keccak256("BRIDGE_ROLE");
    bytes32 public constant COMPLIANCE_ROLE = keccak256("COMPLIANCE_ROLE");
    bytes32 public constant PAUSER_ROLE = keccak256("PAUSER_ROLE");

    mapping(address account => bool) public allowed;

    event AllowListChanged(address indexed account, bool allowed, address indexed by);

    error BridgedRWAToken__ZeroAddress();
    error BridgedRWAToken__NotAllowed(address account);

    constructor(address admin, address compliance, address pauser)
        ERC20("Bridged Simulated Bond Token", "bsEXB")
    {
        if (admin == address(0) || compliance == address(0) || pauser == address(0)) {
            revert BridgedRWAToken__ZeroAddress();
        }
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(COMPLIANCE_ROLE, compliance);
        _grantRole(PAUSER_ROLE, pauser);
    }

    function decimals() public pure override returns (uint8) {
        return 6;
    }

    function mint(address to, uint256 amount) external onlyRole(BRIDGE_ROLE) {
        _mint(to, amount);
    }

    function burn(address from, uint256 amount) external onlyRole(BRIDGE_ROLE) {
        _burn(from, amount);
    }

    function setAllowed(address account, bool isAllowed) external onlyRole(COMPLIANCE_ROLE) {
        if (account == address(0)) revert BridgedRWAToken__ZeroAddress();
        allowed[account] = isAllowed;
        emit AllowListChanged(account, isAllowed, msg.sender);
    }

    function pause() external onlyRole(PAUSER_ROLE) {
        _pause();
    }

    function unpause() external onlyRole(DEFAULT_ADMIN_ROLE) {
        _unpause();
    }

    function _update(address from, address to, uint256 value) internal override whenNotPaused {
        if (to != address(0) && !allowed[to]) revert BridgedRWAToken__NotAllowed(to);
        if (from != address(0) && to != address(0) && !allowed[from]) {
            revert BridgedRWAToken__NotAllowed(from);
        }
        super._update(from, to, value);
    }

    function _conflictingRolePairs() internal pure override returns (bytes32[2][] memory p) {
        p = new bytes32[2][](3);
        p[0] = [DEFAULT_ADMIN_ROLE, BRIDGE_ROLE];
        p[1] = [BRIDGE_ROLE, COMPLIANCE_ROLE];
        p[2] = [DEFAULT_ADMIN_ROLE, PAUSER_ROLE];
    }
}

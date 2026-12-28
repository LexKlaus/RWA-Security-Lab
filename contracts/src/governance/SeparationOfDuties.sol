// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/// @title SeparationOfDuties
/// @notice AccessControl that refuses to give one account two roles that must stay apart (control CTL-02,
///         requirement SR-06, Module 05). Example: the account that may mint must not also be the administrator that
///         grants roles, or a single compromised key could both create supply and hide it.
/// @dev    Each inheriting contract lists its conflicting role pairs in `_conflictingRolePairs`. The check sits in
///         `_grantRole`, which OpenZeppelin calls for constructor grants and for `grantRole` alike, so there is no
///         second path that skips it. It only sees roles inside ONE contract; conflicts across contracts (for
///         example "minter on the token is also the custodian signer") are checked off-chain by the role audit in
///         backend/app/services/role_audit.py against 05-access-control/role-matrix.yaml.
///         Educational code: not audited, holds no real value.
abstract contract SeparationOfDuties is AccessControl {
    error SeparationOfDuties__ConflictingRole(address account, bytes32 role, bytes32 heldRole);

    /// @dev Pairs (a, b) that one account may never hold together. Order inside a pair does not matter.
    function _conflictingRolePairs() internal pure virtual returns (bytes32[2][] memory);

    /// @notice True when `role` and `other` may not be held by the same account.
    function rolesConflict(bytes32 role, bytes32 other) public pure returns (bool) {
        bytes32[2][] memory pairs = _conflictingRolePairs();
        for (uint256 i = 0; i < pairs.length; ++i) {
            if (
                (pairs[i][0] == role && pairs[i][1] == other) || (pairs[i][1] == role && pairs[i][0] == other)
            ) {
                return true;
            }
        }
        return false;
    }

    function _grantRole(bytes32 role, address account) internal virtual override returns (bool) {
        (bool conflict, bytes32 held) = _heldConflictingRole(role, account);
        if (conflict) revert SeparationOfDuties__ConflictingRole(account, role, held);
        return super._grantRole(role, account);
    }

    function _heldConflictingRole(bytes32 role, address account)
        private
        view
        returns (bool conflict, bytes32 held)
    {
        bytes32[2][] memory pairs = _conflictingRolePairs();
        for (uint256 i = 0; i < pairs.length; ++i) {
            bytes32 other = pairs[i][0] == role ? pairs[i][1] : pairs[i][1] == role ? pairs[i][0] : bytes32(0);
            // DEFAULT_ADMIN_ROLE is bytes32(0), so a pair partner equal to zero is only meaningful if the pair
            // really contains `role`; checking the pair membership explicitly avoids that ambiguity.
            bool inPair = pairs[i][0] == role || pairs[i][1] == role;
            if (inPair && hasRole(other, account)) return (true, other);
        }
        return (false, bytes32(0));
    }
}

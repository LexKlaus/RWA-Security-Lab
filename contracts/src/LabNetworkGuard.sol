// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

/// @title LabNetworkGuard
/// @notice Phase 1 foundation contract. Lab contracts inherit this guard so that they refuse to be
///         deployed on any chain other than the local, simulated lab networks.
/// @dev    Educational control CTL-33 (see docs/control-matrix): it reduces the risk that lab code, which is NOT audited and
///         holds no real value, is accidentally deployed to a public network. It is a speed bump,
///         not a security boundary: anyone can strip the check and redeploy the bytecode.
abstract contract LabNetworkGuard {
    /// @dev Anvil default chain id ("Chain A" in the cross-chain simulation).
    uint256 internal constant LAB_CHAIN_A = 31337;
    /// @dev Second isolated Anvil instance used by Module 08 ("Chain B").
    uint256 internal constant LAB_CHAIN_B = 31338;

    error LabNetworkGuard__UnsupportedChain(uint256 chainId);

    constructor() {
        if (!isLabChain(block.chainid)) revert LabNetworkGuard__UnsupportedChain(block.chainid);
    }

    function isLabChain(uint256 chainId) public pure returns (bool) {
        return chainId == LAB_CHAIN_A || chainId == LAB_CHAIN_B;
    }
}

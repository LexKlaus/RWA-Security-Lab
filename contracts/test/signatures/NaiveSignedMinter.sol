// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

/// @title NaiveSignedMinter - DELIBERATELY VULNERABLE, TEST-ONLY
/// @notice The "before" picture for Module 04. It accepts an off-chain signed mint authorisation the way many
///         early contracts did: raw `ecrecover` over `keccak256(abi.encodePacked(to, amount))`. It has no nonce, no
///         expiry, no chain id, no contract address, no s-value check and no zero-address check.
///         Lives under test/ so it can never be deployed by a script. Do not copy.
contract NaiveSignedMinter {
    address public signer;
    mapping(address => uint256) public balanceOf;
    uint256 public totalSupply;

    constructor(address signer_) {
        signer = signer_;
    }

    function mintWithSig(address to, uint256 amount, uint8 v, bytes32 r, bytes32 s) external {
        bytes32 h = keccak256(abi.encodePacked(to, amount));
        require(ecrecover(h, v, r, s) == signer, "bad signature");
        balanceOf[to] += amount;
        totalSupply += amount;
    }
}

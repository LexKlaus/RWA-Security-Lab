// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {LabNetworkGuard} from "../src/LabNetworkGuard.sol";
import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

contract GuardedLabContract is LabNetworkGuard {}

/// @dev Confirms the OpenZeppelin dependency resolves through the pinned remapping.
contract OzSmoke is AccessControl {
    constructor() {
        _grantRole(DEFAULT_ADMIN_ROLE, msg.sender);
    }
}

/// @notice Phase 1 toolchain and environment smoke tests (test IDs ENV-SC-*).
contract LabNetworkGuardTest is Test {
    /// ENV-SC-01: deployment succeeds on the local lab chain id 31337.
    function test_ENV_SC_01_DeploysOnLabChainA() public {
        vm.chainId(31337);
        GuardedLabContract c = new GuardedLabContract();
        assertTrue(c.isLabChain(block.chainid));
    }

    /// ENV-SC-02: deployment succeeds on the second simulated chain (Module 08).
    function test_ENV_SC_02_DeploysOnLabChainB() public {
        vm.chainId(31338);
        new GuardedLabContract();
    }

    /// ENV-SC-03: deployment reverts on Ethereum mainnet's chain id.
    function test_ENV_SC_03_RevertsOnMainnetChainId() public {
        vm.chainId(1);
        vm.expectRevert(abi.encodeWithSelector(LabNetworkGuard.LabNetworkGuard__UnsupportedChain.selector, 1));
        new GuardedLabContract();
    }

    /// ENV-SC-04: fuzz - any chain id other than the two lab ids is rejected.
    function testFuzz_ENV_SC_04_RevertsOnNonLabChain(uint64 chainId) public {
        vm.assume(chainId != 31337 && chainId != 31338 && chainId != 0);
        vm.chainId(chainId);
        vm.expectRevert(
            abi.encodeWithSelector(
                LabNetworkGuard.LabNetworkGuard__UnsupportedChain.selector, uint256(chainId)
            )
        );
        new GuardedLabContract();
    }

    /// ENV-SC-05: OpenZeppelin v5 resolves and role assignment works (dependency smoke test).
    function test_ENV_SC_05_OpenZeppelinResolves() public {
        OzSmoke s = new OzSmoke();
        assertTrue(s.hasRole(s.DEFAULT_ADMIN_ROLE(), address(this)));
    }
}

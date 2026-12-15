// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Script, console2} from "forge-std/Script.sol";
import {LabNetworkGuard} from "../src/LabNetworkGuard.sol";

contract LabSmokeTarget is LabNetworkGuard {
    string public constant NOTICE = "RWA Security Lab - simulated environment, no real assets";
}

/// @notice Deploys a trivial guarded contract to the local Anvil node to prove the dev environment works.
/// @dev Usage (see README): forge script script/DeployLabSmoke.s.sol:DeployLabSmoke --rpc-url $LAB_RPC_URL --broadcast \
///      --private-key $LAB_DEPLOYER_PRIVATE_KEY. The key must be a local Anvil development key.
contract DeployLabSmoke is Script {
    function run() external returns (address deployed) {
        vm.startBroadcast();
        deployed = address(new LabSmokeTarget());
        vm.stopBroadcast();
        console2.log("LabSmokeTarget deployed at", deployed);
        console2.log("chain id", block.chainid);
    }
}

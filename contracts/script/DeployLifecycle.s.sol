// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Script, console2} from "forge-std/Script.sol";
import {RWAToken} from "../src/token/RWAToken.sol";
import {BridgeEndpoint} from "../src/bridge/BridgeEndpoint.sol";
import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {LifecycleConfig, LifecycleA, LifecycleB, LifecycleDeployment} from "./LifecycleDeployment.sol";

/// @notice Deploys the Phase 4 contracts on the two LOCAL Anvil nodes (used by infrastructure/scripts/phase4-e2e.sh).
///         Three runs, in this order, each against its own node:
///           forge script ...:DeployLifecycle --sig "chainB()"   --rpc-url <chain B>   (needs nothing from A)
///           forge script ...:DeployLifecycle --sig "chainA()"   --rpc-url <chain A>   (needs LAB_ENDPOINT_B)
///           forge script ...:DeployLifecycle --sig "finishB()"  --rpc-url <chain B>   (needs LAB_ENDPOINT_A)
/// @dev    Environment (addresses): LAB_APPROVER_1..3, LAB_ISSUER, LAB_ISSUER_2 (chain-B governance, same people),
///         LAB_ORACLE_OPERATOR, LAB_SETTLER, LAB_CASH_AGENT, LAB_PAUSER, LAB_CHAIN_B_COMPLIANCE,
///         LAB_ATTESTER_1..3; on chain A also LAB_RWA_CONTRACT and LAB_TIMELOCK from DeployGoverned.s.sol;
///         optional LAB_MIN_DELAY. Every contract inherits LabNetworkGuard, so nothing deploys outside 31337/31338.
contract DeployLifecycle is Script {
    function _config() internal view returns (LifecycleConfig memory c) {
        address[] memory attesters = new address[](3);
        attesters[0] = vm.envAddress("LAB_ATTESTER_1");
        attesters[1] = vm.envAddress("LAB_ATTESTER_2");
        attesters[2] = vm.envAddress("LAB_ATTESTER_3");
        c = LifecycleConfig({
            deployer: msg.sender,
            oracleOperator: vm.envAddress("LAB_ORACLE_OPERATOR"),
            settler: vm.envAddress("LAB_SETTLER"),
            cashAgent: vm.envAddress("LAB_CASH_AGENT"),
            pauser: vm.envAddress("LAB_PAUSER"),
            complianceOfficer: vm.envAddress("LAB_CHAIN_B_COMPLIANCE"),
            attesters: attesters,
            attesterThreshold: 2,
            maxPerMessage: 1_000_000e6,
            dailyRedemptionCap: 2_000_000e6,
            minPrice18: 0.5e18,
            maxPrice18: 1.5e18,
            maxDeviationBps: 500,
            maxStaleness: 1 days
        });
    }

    function chainB() external {
        require(block.chainid == 31338, "chainB() runs on the chain-B node");
        LifecycleConfig memory c = _config();
        address[] memory approvers = new address[](3);
        approvers[0] = vm.envAddress("LAB_APPROVER_1");
        approvers[1] = vm.envAddress("LAB_APPROVER_2");
        approvers[2] = vm.envAddress("LAB_APPROVER_3");
        address[] memory requesters = new address[](2);
        requesters[0] = vm.envAddress("LAB_ISSUER");
        requesters[1] = vm.envAddress("LAB_ISSUER_2");
        vm.startBroadcast();
        c.deployer = msg.sender;
        LifecycleB memory b = LifecycleDeployment.deployChainB(
            c, approvers, requesters, 2, vm.envOr("LAB_MIN_DELAY", uint256(2 days))
        );
        vm.stopBroadcast();
        console2.log("LAB_B_TIMELOCK=%s", address(b.timelock));
        console2.log("LAB_B_QUORUM=%s", address(b.quorum));
        console2.log("LAB_B_BRIDGED_RWA=%s", address(b.token));
        console2.log("LAB_ENDPOINT_B=%s", address(b.endpoint));
        console2.log("LAB_B_CASH=%s", address(b.cash));
        console2.log("LAB_HTLC_B=%s", address(b.htlc));
    }

    function chainA() external {
        require(block.chainid == 31337, "chainA() runs on the chain-A node");
        LifecycleConfig memory c = _config();
        RWAToken token = RWAToken(vm.envAddress("LAB_RWA_CONTRACT"));
        address timelock = vm.envAddress("LAB_TIMELOCK");
        vm.startBroadcast();
        c.deployer = msg.sender;
        LifecycleA memory a =
            LifecycleDeployment.deployChainA(c, token, timelock, vm.envAddress("LAB_ENDPOINT_B"));
        vm.stopBroadcast();
        console2.log("LAB_ORACLE=%s", address(a.oracle));
        console2.log("LAB_CASH=%s", address(a.cash));
        console2.log("LAB_QUEUE=%s", address(a.queue));
        console2.log("LAB_VAULT=%s", address(a.vault));
        console2.log("LAB_ENDPOINT_A=%s", address(a.endpoint));
        console2.log("LAB_HTLC_A=%s", address(a.htlc));
    }

    function finishB() external {
        require(block.chainid == 31338, "finishB() runs on the chain-B node");
        LifecycleB memory b;
        b.endpoint = BridgeEndpoint(vm.envAddress("LAB_ENDPOINT_B"));
        b.timelock = TimelockController(payable(vm.envAddress("LAB_B_TIMELOCK")));
        vm.startBroadcast();
        LifecycleDeployment.finishChainB(b, msg.sender, vm.envAddress("LAB_ENDPOINT_A"));
        vm.stopBroadcast();
        console2.log("LAB_B_PEER=%s", b.endpoint.peerEndpoint());
    }
}

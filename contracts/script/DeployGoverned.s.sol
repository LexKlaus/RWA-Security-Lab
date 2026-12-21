// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Script, console2} from "forge-std/Script.sol";
import {GovernedConfig, GovernedSystem, GovernedDeployment} from "./GovernedDeployment.sol";

/// @notice Deploys the governed Phase 3 system to the LOCAL Anvil node (used by infrastructure/scripts/phase3-e2e.sh).
/// @dev    Environment (addresses): LAB_APPROVER_1..3 (simulated signer keys held by the Python signer service),
///         LAB_ISSUER, LAB_ISSUER_2, LAB_BURNER, LAB_PAUSER, LAB_COMPLIANCE_OFFICER, LAB_REGISTRAR,
///         LAB_KYC_PROVIDER, LAB_CUSTODIAN_SIGNER; optional LAB_MIN_DELAY (seconds, default 2 days).
///         The broadcaster deploys and then renounces every role (GovernedDeployment). Every contract inherits
///         LabNetworkGuard, so this reverts on any chain other than 31337/31338.
contract DeployGoverned is Script {
    function run() external {
        address[] memory approvers = new address[](3);
        approvers[0] = vm.envAddress("LAB_APPROVER_1");
        approvers[1] = vm.envAddress("LAB_APPROVER_2");
        approvers[2] = vm.envAddress("LAB_APPROVER_3");
        address[] memory requesters = new address[](2);
        requesters[0] = vm.envAddress("LAB_ISSUER");
        requesters[1] = vm.envAddress("LAB_ISSUER_2");

        GovernedConfig memory c = GovernedConfig({
            deployer: msg.sender,
            approvers: approvers,
            requesters: requesters,
            threshold: 2,
            minDelay: vm.envOr("LAB_MIN_DELAY", uint256(2 days)),
            issuer: requesters[0],
            burner: vm.envAddress("LAB_BURNER"),
            pauser: vm.envAddress("LAB_PAUSER"),
            complianceOfficer: vm.envAddress("LAB_COMPLIANCE_OFFICER"),
            registrar: vm.envAddress("LAB_REGISTRAR"),
            kycProvider: vm.envAddress("LAB_KYC_PROVIDER"),
            custodianSigner: vm.envAddress("LAB_CUSTODIAN_SIGNER")
        });

        vm.startBroadcast();
        c.deployer = msg.sender;
        GovernedSystem memory s = GovernedDeployment.deploy(c);
        vm.stopBroadcast();

        console2.log("LAB_QUORUM=%s", address(s.quorum));
        console2.log("LAB_TIMELOCK=%s", address(s.timelock));
        console2.log("LAB_ASSET_REGISTRY=%s", address(s.registry));
        console2.log("LAB_RESERVE_VERIFICATION=%s", address(s.rv));
        console2.log("LAB_IDENTITY_REGISTRY=%s", address(s.ids));
        console2.log("LAB_COMPLIANCE=%s", address(s.compliance));
        console2.log("LAB_RWA_CONTRACT=%s", address(s.token));
        console2.log("LAB_PROGRAMME_CONFIG=%s", address(s.config));
        console2.log("LAB_DEPLOYER=%s", c.deployer);
    }
}

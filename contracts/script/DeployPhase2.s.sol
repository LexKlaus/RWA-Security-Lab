// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Script, console2} from "forge-std/Script.sol";
import {AssetRegistry} from "../src/reserves/AssetRegistry.sol";
import {ReserveVerification} from "../src/reserves/ReserveVerification.sol";
import {IdentityRegistry} from "../src/identity/IdentityRegistry.sol";
import {Compliance} from "../src/identity/Compliance.sol";
import {RWAToken} from "../src/token/RWAToken.sol";

/// @notice Deploys the Phase 2 contracts to the LOCAL Anvil node and hands each operational role to a different
///         account. Used by infrastructure/scripts/phase2-e2e.sh.
/// @dev    Environment: LAB_CUSTODIAN_SIGNER, LAB_ASSET_MANAGER, LAB_REGISTRAR, LAB_KYC_PROVIDER, LAB_MINTER,
///         LAB_COMPLIANCE_OFFICER, LAB_BURNER (addresses). Minter and burner must differ (separation of duties,
///         enforced on-chain since Phase 3). The broadcaster becomes DEFAULT_ADMIN on every contract.
///         Every contract inherits LabNetworkGuard, so this reverts on any chain other than 31337/31338.
contract DeployPhase2 is Script {
    function run() external {
        address custodianSigner = vm.envAddress("LAB_CUSTODIAN_SIGNER");
        address assetManager = vm.envAddress("LAB_ASSET_MANAGER");
        address registrar = vm.envAddress("LAB_REGISTRAR");
        address kycProvider = vm.envAddress("LAB_KYC_PROVIDER");
        address minter = vm.envAddress("LAB_MINTER");
        address complianceOfficer = vm.envAddress("LAB_COMPLIANCE_OFFICER");
        address burner = vm.envAddress("LAB_BURNER");

        vm.startBroadcast();
        address admin = msg.sender;
        AssetRegistry registry = new AssetRegistry(admin, assetManager);
        ReserveVerification rv = new ReserveVerification(
            admin, registry, keccak256("ECT-SIM-01"), custodianSigner, uint64(1 days)
        );
        IdentityRegistry ids = new IdentityRegistry(admin, registrar, admin);
        Compliance compliance = new Compliance(admin, ids);
        RWAToken token = new RWAToken("Simulated Examplia Bond Token", "sEXB", admin, ids, compliance, rv);
        ids.setTrustedIssuer(kycProvider, (1 << 1) | (1 << 2));
        token.grantRole(token.MINTER_ROLE(), minter);
        token.grantRole(token.BURNER_ROLE(), burner);
        token.grantRole(token.COMPLIANCE_ROLE(), complianceOfficer);
        compliance.grantRole(compliance.COMPLIANCE_ADMIN_ROLE(), complianceOfficer);
        vm.stopBroadcast();

        console2.log("LAB_ASSET_REGISTRY=%s", address(registry));
        console2.log("LAB_RESERVE_VERIFICATION=%s", address(rv));
        console2.log("LAB_IDENTITY_REGISTRY=%s", address(ids));
        console2.log("LAB_COMPLIANCE=%s", address(compliance));
        console2.log("LAB_RWA_CONTRACT=%s", address(token));
    }
}

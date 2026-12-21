// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {ERC1967Proxy} from "@openzeppelin/contracts/proxy/ERC1967/ERC1967Proxy.sol";
import {AssetRegistry} from "../src/reserves/AssetRegistry.sol";
import {ReserveVerification} from "../src/reserves/ReserveVerification.sol";
import {IdentityRegistry} from "../src/identity/IdentityRegistry.sol";
import {Compliance} from "../src/identity/Compliance.sol";
import {RWAToken} from "../src/token/RWAToken.sol";
import {ApprovalQuorum} from "../src/governance/ApprovalQuorum.sol";
import {ProgrammeConfig} from "../src/governance/ProgrammeConfig.sol";

/// @notice Who gets which role in the governed (Phase 3) deployment. See 05-access-control/role-matrix.yaml.
struct GovernedConfig {
    address deployer; // temporary admin during deployment; holds no role afterwards
    address[] approvers; // Governance Administrator: M-of-N approvers in ApprovalQuorum
    address[] requesters; // Issuer: may submit approved operations
    uint256 threshold;
    uint256 minDelay; // TimelockController minimum delay
    address issuer; // ISSUER_ROLE on ProgrammeConfig (investor notices)
    address burner;
    address pauser;
    address complianceOfficer;
    address registrar;
    address kycProvider; // external trusted claim issuer
    address custodianSigner;
}

struct GovernedSystem {
    ApprovalQuorum quorum;
    TimelockController timelock;
    AssetRegistry registry;
    ReserveVerification rv;
    IdentityRegistry ids;
    Compliance compliance;
    RWAToken token;
    ProgrammeConfig config;
    ProgrammeConfig configImplementation;
}

/// @title GovernedDeployment
/// @notice Deploys the lab platform so that no single key controls it (Module 05, CTL-01/02/06/07):
///         * ApprovalQuorum (M-of-N) is the only proposer and canceller of the TimelockController;
///         * the TimelockController is self-administered (no admin) and holds DEFAULT_ADMIN_ROLE everywhere, plus
///           every configuration role (reserve admin, asset manager, trusted-issuer admin, recovery agent);
///         * the quorum itself holds MINTER_ROLE, so issuance needs a requester plus M approvers (SR-06, SR-07);
///         * operational roles that must act at once (pauser, burner, compliance, registrar) are separate keys;
///         * the deployer renounces everything it held at the end.
///         Used by test/governance/GovernedFixture.sol and script/DeployGoverned.s.sol, so tests and the Anvil
///         end-to-end run exercise the same wiring.
library GovernedDeployment {
    bytes32 internal constant CUSTODIAN_ID = keccak256("ECT-SIM-01");
    bytes32 internal constant DEFAULT_ADMIN_ROLE = 0x00;

    function deploy(GovernedConfig memory c) internal returns (GovernedSystem memory s) {
        address d = c.deployer;

        // 1. Platform contracts, with the deployer as temporary administrator.
        s.registry = new AssetRegistry(d, d);
        s.rv = new ReserveVerification(d, s.registry, CUSTODIAN_ID, c.custodianSigner, uint64(1 days));
        s.ids = new IdentityRegistry(d, c.registrar, d);
        s.compliance = new Compliance(d, s.ids);
        s.token = new RWAToken("Simulated Examplia Bond Token", "sEXB", d, s.ids, s.compliance, s.rv);

        // 2. Timelock and quorum depend on each other's address (quorum = proposer, timelock = allowed target).
        //    The timelock is created with the deployer as temporary admin and no proposer, the quorum is created
        //    with the timelock in its allow-list, then the quorum becomes proposer/canceller and the deployer
        //    gives up the timelock admin role. Executors: address(0), i.e. anyone may execute a READY operation;
        //    the content was fixed and approved when it was scheduled.
        address[] memory executors = new address[](1);
        s.timelock = new TimelockController(c.minDelay, new address[](0), executors, d);

        address[] memory targets = new address[](2);
        targets[0] = address(s.timelock);
        targets[1] = address(s.token);
        s.quorum = new ApprovalQuorum(c.approvers, c.requesters, c.threshold, targets);

        s.timelock.grantRole(s.timelock.PROPOSER_ROLE(), address(s.quorum));
        s.timelock.grantRole(s.timelock.CANCELLER_ROLE(), address(s.quorum));
        // From here on the timelock administers itself: role and delay changes need schedule + delay.
        s.timelock.renounceRole(DEFAULT_ADMIN_ROLE, d);

        address tl = address(s.timelock);

        // 3. Asset registry: configuration is timelocked.
        s.registry.grantRole(s.registry.ASSET_MANAGER_ROLE(), tl);
        s.registry.grantRole(DEFAULT_ADMIN_ROLE, tl);
        s.registry.renounceRole(s.registry.ASSET_MANAGER_ROLE(), d);
        s.registry.renounceRole(DEFAULT_ADMIN_ROLE, d);

        // 4. Reserve verification: custodian signer rotation and freshness window are timelocked.
        s.rv.grantRole(s.rv.RESERVE_ADMIN_ROLE(), tl);
        s.rv.grantRole(DEFAULT_ADMIN_ROLE, tl);
        s.rv.renounceRole(s.rv.RESERVE_ADMIN_ROLE(), d);
        s.rv.renounceRole(DEFAULT_ADMIN_ROLE, d);

        // 5. Identity registry: the registrar onboards at once; trusted-issuer changes are timelocked.
        s.ids.setTrustedIssuer(c.kycProvider, (1 << 1) | (1 << 2));
        s.ids.grantRole(s.ids.ISSUER_ADMIN_ROLE(), tl);
        s.ids.grantRole(DEFAULT_ADMIN_ROLE, tl);
        s.ids.renounceRole(s.ids.ISSUER_ADMIN_ROLE(), d);
        s.ids.renounceRole(DEFAULT_ADMIN_ROLE, d);

        // 6. Compliance rules: the compliance officer acts at once (e.g. sanctions); role grants are timelocked.
        s.compliance.grantRole(s.compliance.COMPLIANCE_ADMIN_ROLE(), c.complianceOfficer);
        s.compliance.grantRole(DEFAULT_ADMIN_ROLE, tl);
        s.compliance.renounceRole(s.compliance.COMPLIANCE_ADMIN_ROLE(), d);
        s.compliance.renounceRole(DEFAULT_ADMIN_ROLE, d);

        // 7. Token: issuance needs M-of-N; recovery execution and unpause need M-of-N plus the delay.
        s.token.grantRole(s.token.MINTER_ROLE(), address(s.quorum));
        s.token.grantRole(s.token.BURNER_ROLE(), c.burner);
        s.token.grantRole(s.token.PAUSER_ROLE(), c.pauser);
        s.token.grantRole(s.token.COMPLIANCE_ROLE(), c.complianceOfficer);
        s.token.grantRole(s.token.RECOVERY_AGENT_ROLE(), tl);
        s.token.grantRole(DEFAULT_ADMIN_ROLE, tl);
        s.token.renounceRole(DEFAULT_ADMIN_ROLE, d);

        // 8. Upgradeable programme terms behind an ERC-1967 proxy; only the timelock may upgrade.
        s.configImplementation = new ProgrammeConfig();
        s.config = ProgrammeConfig(
            address(
                new ERC1967Proxy(
                    address(s.configImplementation),
                    abi.encodeCall(
                        ProgrammeConfig.initialize,
                        (tl, c.issuer, 425, uint64(block.timestamp + 5 * 365 days), keccak256("SIM-TERMS-v1"))
                    )
                )
            )
        );
    }
}

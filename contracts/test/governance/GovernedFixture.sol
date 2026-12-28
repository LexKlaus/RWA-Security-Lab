// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test, Vm} from "forge-std/Test.sol";
import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {AssetRegistry} from "../../src/reserves/AssetRegistry.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";
import {IdentityRegistry} from "../../src/identity/IdentityRegistry.sol";
import {Compliance} from "../../src/identity/Compliance.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {ApprovalQuorum} from "../../src/governance/ApprovalQuorum.sol";
import {ProgrammeConfig} from "../../src/governance/ProgrammeConfig.sol";
import {GovernedConfig, GovernedSystem, GovernedDeployment} from "../../script/GovernedDeployment.sol";

/// @notice Deploys the governed (Phase 3) system exactly as script/DeployGoverned.s.sol does, and offers helpers to
///         collect M-of-N approvals and to drive operations through the TimelockController.
abstract contract GovernedFixture is Test {
    uint256 internal constant START = 1_797_696_000; // 2026-12-19T16:00:00Z, same as the Python fixtures
    uint256 internal constant MIN_DELAY = 2 days;
    uint256 internal constant THRESHOLD = 2;

    // Simulated approver keys (Governance Administrator, 2-of-3). Derived from public labels: lab-only, no value.
    // The same derivation is used by backend/app/services/signer.py (lab_approver_key).
    uint256 internal approver1Pk = uint256(keccak256("rwa-lab:simulated-approver-key:1"));
    uint256 internal approver2Pk = uint256(keccak256("rwa-lab:simulated-approver-key:2"));
    uint256 internal approver3Pk = uint256(keccak256("rwa-lab:simulated-approver-key:3"));
    uint256 internal outsiderPk = uint256(keccak256("rwa-lab:not-an-approver"));
    uint256 internal custodianPk = uint256(keccak256("rwa-lab:simulated-custodian-signing-key:v1"));

    address internal approver1;
    address internal approver2;
    address internal approver3;
    address internal outsider;
    address internal custodianSigner;

    address internal issuer = makeAddr("issuer");
    address internal issuer2 = makeAddr("issuer2");
    address internal burner = makeAddr("burner");
    address internal pauser = makeAddr("pauser");
    address internal complianceOfficer = makeAddr("complianceOfficer");
    address internal registrar = makeAddr("registrar");
    address internal kycProvider = makeAddr("kycProvider");
    address internal auditor = makeAddr("auditor");
    address internal oracleOperator = makeAddr("oracleOperator");
    address internal attacker = makeAddr("attacker");

    address internal alice = makeAddr("alice");
    address internal aliceNewWallet = makeAddr("aliceNewWallet");
    address internal bob = makeAddr("bob");
    bytes32 internal constant ALICE_REF = keccak256("fixture:identity:alice");
    bytes32 internal constant BOB_REF = keccak256("fixture:identity:bob");
    bytes32 internal constant CUSTODIAN_ID = keccak256("ECT-SIM-01");

    GovernedSystem internal sys;
    ApprovalQuorum internal quorum;
    TimelockController internal timelock;
    AssetRegistry internal registry;
    ReserveVerification internal rv;
    IdentityRegistry internal ids;
    Compliance internal compliance;
    RWAToken internal token;
    ProgrammeConfig internal config;

    uint256 internal nextNonce = 1;
    uint64 internal attSeq;

    function _deployGoverned() internal {
        vm.chainId(31337);
        vm.warp(START);
        approver1 = vm.addr(approver1Pk);
        approver2 = vm.addr(approver2Pk);
        approver3 = vm.addr(approver3Pk);
        outsider = vm.addr(outsiderPk);
        custodianSigner = vm.addr(custodianPk);

        address[] memory approvers = new address[](3);
        approvers[0] = approver1;
        approvers[1] = approver2;
        approvers[2] = approver3;
        address[] memory requesters = new address[](2);
        requesters[0] = issuer;
        requesters[1] = issuer2;

        sys = GovernedDeployment.deploy(
            GovernedConfig({
                deployer: address(this),
                approvers: approvers,
                requesters: requesters,
                threshold: THRESHOLD,
                minDelay: MIN_DELAY,
                issuer: issuer,
                burner: burner,
                pauser: pauser,
                complianceOfficer: complianceOfficer,
                registrar: registrar,
                kycProvider: kycProvider,
                custodianSigner: custodianSigner
            })
        );
        quorum = sys.quorum;
        timelock = sys.timelock;
        registry = sys.registry;
        rv = sys.rv;
        ids = sys.ids;
        compliance = sys.compliance;
        token = sys.token;
        config = sys.config;

        _onboard(alice, ALICE_REF);
        _onboard(bob, BOB_REF);
    }

    function _onboard(address wallet, bytes32 ref) internal {
        vm.prank(registrar);
        ids.registerIdentity(wallet, ref, 901);
        vm.startPrank(kycProvider);
        ids.issueClaim(ref, 1, keccak256(abi.encode(ref, "kyc")), uint64(vm.getBlockTimestamp() + 365 days));
        ids.issueClaim(
            ref, 2, keccak256(abi.encode(ref, "eligible")), uint64(vm.getBlockTimestamp() + 365 days)
        );
        vm.stopPrank();
    }

    function _attest(uint256 value) internal {
        attSeq += 1;
        ReserveVerification.Attestation memory a = ReserveVerification.Attestation({
            sequence: attSeq,
            asOf: uint64(vm.getBlockTimestamp()),
            recordCount: 5,
            merkleRoot: keccak256(abi.encode("root", attSeq)),
            eligibleReserveValue: value
        });
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(custodianPk, rv.attestationDigest(a));
        rv.submitAttestation(a, abi.encodePacked(r, s, v));
    }

    // ------------------------------------------------------------------ M-of-N approval helpers

    function _sig(uint256 pk, bytes32 digest) internal pure returns (bytes memory) {
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(pk, digest);
        return abi.encodePacked(r, s, v);
    }

    /// @dev Signatures from `pks` over the operation, sorted by signer address as the quorum requires.
    function _approvals(
        ApprovalQuorum q,
        address target,
        bytes memory data,
        address requester,
        uint256 nonce,
        uint64 deadline,
        uint256[] memory pks
    ) internal view returns (bytes[] memory sigs) {
        bytes32 digest = q.operationDigest(target, keccak256(data), requester, nonce, deadline);
        uint256[] memory sorted = _sortByAddress(pks);
        sigs = new bytes[](sorted.length);
        for (uint256 i = 0; i < sorted.length; ++i) {
            sigs[i] = _sig(sorted[i], digest);
        }
    }

    function _sortByAddress(uint256[] memory pks) internal pure returns (uint256[] memory out) {
        out = new uint256[](pks.length);
        for (uint256 i = 0; i < pks.length; ++i) {
            out[i] = pks[i];
        }
        for (uint256 i = 1; i < out.length; ++i) {
            uint256 k = out[i];
            uint256 j = i;
            while (j > 0 && vm.addr(out[j - 1]) > vm.addr(k)) {
                out[j] = out[j - 1];
                --j;
            }
            out[j] = k;
        }
    }

    function _pks(uint256 a, uint256 b) internal pure returns (uint256[] memory p) {
        p = new uint256[](2);
        p[0] = a;
        p[1] = b;
    }

    function _deadline() internal view returns (uint64) {
        return uint64(vm.getBlockTimestamp() + 1 days);
    }

    /// @dev issuer requests, approvers 1 and 2 approve, issuer executes.
    function _quorumExec(address target, bytes memory data) internal returns (bytes memory) {
        uint256 nonce = nextNonce++;
        uint64 deadline = _deadline();
        bytes[] memory sigs =
            _approvals(quorum, target, data, issuer, nonce, deadline, _pks(approver1Pk, approver2Pk));
        vm.prank(issuer);
        return quorum.execute(target, data, nonce, deadline, sigs);
    }

    // ------------------------------------------------------------------ timelock helpers

    function _schedule(address target, bytes memory data, bytes32 salt) internal {
        _quorumExec(
            address(timelock),
            abi.encodeCall(TimelockController.schedule, (target, 0, data, bytes32(0), salt, MIN_DELAY))
        );
    }

    function _executeAfterDelay(address target, bytes memory data, bytes32 salt) internal {
        vm.warp(vm.getBlockTimestamp() + MIN_DELAY);
        timelock.execute(target, 0, data, bytes32(0), salt);
    }

    /// @dev Full governance path: quorum schedules, delay passes, anyone executes.
    function _govern(address target, bytes memory data, bytes32 salt) internal {
        _schedule(target, data, salt);
        _executeAfterDelay(target, data, salt);
    }

    function _logsWithTopic(Vm.Log[] memory logs, address emitter, bytes32 topic0)
        internal
        pure
        returns (uint256 n)
    {
        for (uint256 i = 0; i < logs.length; ++i) {
            if (logs[i].emitter == emitter && logs[i].topics.length > 0 && logs[i].topics[0] == topic0) ++n;
        }
    }
}

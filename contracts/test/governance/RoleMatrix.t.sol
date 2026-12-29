// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Vm} from "forge-std/Test.sol";
import {GovernedFixture} from "./GovernedFixture.sol";
import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {UUPSUpgradeable} from "@openzeppelin/contracts/proxy/utils/UUPSUpgradeable.sol";
import {IERC1967} from "@openzeppelin/contracts/interfaces/IERC1967.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {Compliance} from "../../src/identity/Compliance.sol";
import {IdentityRegistry} from "../../src/identity/IdentityRegistry.sol";
import {AssetRegistry} from "../../src/reserves/AssetRegistry.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";
import {ApprovalQuorum} from "../../src/governance/ApprovalQuorum.sol";
import {ProgrammeConfig} from "../../src/governance/ProgrammeConfig.sol";
import {ProgrammeConfigV2} from "./ProgrammeConfigV2.sol";

/// @notice Module 05 - the role matrix (CTL-01 least privilege, CTL-41 security events, acceptance AC-02).
///         Every privileged function of the governed deployment is called by EVERY lab actor:
///         * the authorised holder(s) must succeed AND the call must emit its security event;
///         * everyone else must be refused with an authorisation error (not some unrelated business error).
///         The same functions and holders are listed in 05-access-control/role-matrix.yaml; the Python test
///         RM-PY-03 fails if a function appears in one place and not the other.
///         Test IDs RBAC-SC-01 (matrix), RBAC-SC-02 (actor coverage).
contract RoleMatrixTest is GovernedFixture {
    struct Entry {
        string name;
        address target;
        bytes data;
        address allowed;
        address allowed2; // second legitimate holder, or address(0)
        bytes32 eventTopic;
        address prepActor; // optional preparation call made after the snapshot
        address prepTarget;
        bytes prepData;
    }

    Entry[] internal entries;
    address[] internal actors;
    ProgrammeConfigV2 internal v2;
    bytes32 internal constant NEW_ASSET = keccak256("SIM-GB-2033");

    function setUp() public {
        _deployGoverned();
        _onboard(aliceNewWallet, ALICE_REF);
        // Recovery 1 is proposed and its delay has passed, so execute/cancel entries have something to act on.
        vm.prank(complianceOfficer);
        token.proposeRecovery(alice, aliceNewWallet);
        vm.warp(vm.getBlockTimestamp() + token.RECOVERY_DELAY());
        _attest(1_000_000e6);
        _quorumExec(address(token), abi.encodeCall(RWAToken.mint, (alice, 100e6)));
        v2 = new ProgrammeConfigV2();

        actors = [
            address(timelock),
            address(quorum),
            issuer,
            issuer2,
            approver1,
            approver2,
            approver3,
            burner,
            pauser,
            complianceOfficer,
            registrar,
            kycProvider,
            custodianSigner,
            auditor,
            oracleOperator,
            address(this),
            attacker
        ];
        _buildEntries();
    }

    function _add(string memory name, address target, bytes memory data, address allowed, bytes32 topic)
        internal
    {
        entries.push(Entry(name, target, data, allowed, address(0), topic, address(0), address(0), ""));
    }

    function _addPrep(
        string memory name,
        address target,
        bytes memory data,
        address allowed,
        bytes32 topic,
        address prepActor,
        address prepTarget,
        bytes memory prepData
    ) internal {
        entries.push(Entry(name, target, data, allowed, address(0), topic, prepActor, prepTarget, prepData));
    }

    function _buildEntries() internal {
        _tokenEntries();
        _complianceEntries();
        _identityEntries();
        _assetEntries();
        _reserveEntries();
        _quorumEntries();
        _configEntries();
        _timelockEntries();
    }

    function _tokenEntries() internal {
        address tl = address(timelock);
        address q = address(quorum);
        address newcomer = makeAddr("newcomer");
        bytes32 granted = IAccessControl.RoleGranted.selector;
        bytes32 revoked = IAccessControl.RoleRevoked.selector;
        // RWAToken
        _add(
            "RWAToken.mint",
            address(token),
            abi.encodeCall(RWAToken.mint, (bob, 1e6)),
            q,
            RWAToken.Issued.selector
        );
        _add(
            "RWAToken.burn",
            address(token),
            abi.encodeCall(RWAToken.burn, (alice, 1e6)),
            burner,
            RWAToken.Redeemed.selector
        );
        _add(
            "RWAToken.setFrozen",
            address(token),
            abi.encodeCall(RWAToken.setFrozen, (bob, true)),
            complianceOfficer,
            RWAToken.WalletFrozen.selector
        );
        _add(
            "RWAToken.pause",
            address(token),
            abi.encodeCall(RWAToken.pause, ()),
            pauser,
            Pausable.Paused.selector
        );
        _addPrep(
            "RWAToken.unpause",
            address(token),
            abi.encodeCall(RWAToken.unpause, ()),
            tl,
            Pausable.Unpaused.selector,
            pauser,
            address(token),
            abi.encodeCall(RWAToken.pause, ())
        );
        _add(
            "RWAToken.proposeRecovery",
            address(token),
            abi.encodeCall(RWAToken.proposeRecovery, (alice, aliceNewWallet)),
            complianceOfficer,
            RWAToken.RecoveryProposed.selector
        );
        _add(
            "RWAToken.cancelRecovery",
            address(token),
            abi.encodeCall(RWAToken.cancelRecovery, (1)),
            complianceOfficer,
            RWAToken.RecoveryCancelled.selector
        );
        _add(
            "RWAToken.executeRecovery",
            address(token),
            abi.encodeCall(RWAToken.executeRecovery, (1)),
            tl,
            RWAToken.RecoveryExecuted.selector
        );
        _add(
            "RWAToken.grantRole",
            address(token),
            abi.encodeCall(IAccessControl.grantRole, (token.PAUSER_ROLE(), newcomer)),
            tl,
            granted
        );
        _add(
            "RWAToken.revokeRole",
            address(token),
            abi.encodeCall(IAccessControl.revokeRole, (token.PAUSER_ROLE(), pauser)),
            tl,
            revoked
        );
    }

    function _complianceEntries() internal {
        address tl = address(timelock);
        address newcomer = makeAddr("newcomer");
        bytes32 granted = IAccessControl.RoleGranted.selector;
        // Compliance
        _add(
            "Compliance.setCountryBlocked",
            address(compliance),
            abi.encodeCall(Compliance.setCountryBlocked, (uint16(999), true)),
            complianceOfficer,
            Compliance.CountryBlockSet.selector
        );
        _add(
            "Compliance.setMaxBalancePerWallet",
            address(compliance),
            abi.encodeCall(Compliance.setMaxBalancePerWallet, (1_000_000e6)),
            complianceOfficer,
            Compliance.MaxBalancePerWalletSet.selector
        );
        _add(
            "Compliance.setMaxBalancePerIdentity",
            address(compliance),
            abi.encodeCall(Compliance.setMaxBalancePerIdentity, (1_000_000e6)),
            complianceOfficer,
            Compliance.MaxBalancePerIdentitySet.selector
        );
        _add(
            "Compliance.setLimitExempt",
            address(compliance),
            abi.encodeCall(Compliance.setLimitExempt, (keccak256("escrow"), true)),
            complianceOfficer,
            Compliance.LimitExemptionSet.selector
        );
        _add(
            "Compliance.grantRole",
            address(compliance),
            abi.encodeCall(IAccessControl.grantRole, (compliance.COMPLIANCE_ADMIN_ROLE(), newcomer)),
            tl,
            granted
        );
    }

    function _identityEntries() internal {
        address tl = address(timelock);
        address newcomer = makeAddr("newcomer");
        bytes32 granted = IAccessControl.RoleGranted.selector;
        // IdentityRegistry
        _add(
            "IdentityRegistry.registerIdentity",
            address(ids),
            abi.encodeCall(
                IdentityRegistry.registerIdentity, (newcomer, keccak256("ref:newcomer"), uint16(901))
            ),
            registrar,
            IdentityRegistry.IdentityRegistered.selector
        );
        _add(
            "IdentityRegistry.removeIdentity",
            address(ids),
            abi.encodeCall(IdentityRegistry.removeIdentity, (bob)),
            registrar,
            IdentityRegistry.IdentityRemoved.selector
        );
        _add(
            "IdentityRegistry.updateCountry",
            address(ids),
            abi.encodeCall(IdentityRegistry.updateCountry, (bob, uint16(902))),
            registrar,
            IdentityRegistry.CountryUpdated.selector
        );
        _add(
            "IdentityRegistry.setTrustedIssuer",
            address(ids),
            abi.encodeCall(IdentityRegistry.setTrustedIssuer, (newcomer, uint256(1 << 1))),
            tl,
            IdentityRegistry.TrustedIssuerSet.selector
        );
        uint8[] memory topics = new uint8[](1);
        topics[0] = 1;
        _add(
            "IdentityRegistry.setRequiredTopics",
            address(ids),
            abi.encodeCall(IdentityRegistry.setRequiredTopics, (topics)),
            tl,
            IdentityRegistry.RequiredTopicsSet.selector
        );
        _add(
            "IdentityRegistry.issueClaim",
            address(ids),
            abi.encodeCall(
                IdentityRegistry.issueClaim,
                (BOB_REF, uint8(1), keccak256("renewed"), uint64(block.timestamp + 30 days))
            ),
            kycProvider,
            IdentityRegistry.ClaimIssued.selector
        );
        entries.push(
            Entry(
                "IdentityRegistry.revokeClaim",
                address(ids),
                abi.encodeCall(IdentityRegistry.revokeClaim, (BOB_REF, uint8(1))),
                kycProvider,
                tl, // the trusted-issuer administrator may also revoke
                IdentityRegistry.ClaimRevoked.selector,
                address(0),
                address(0),
                ""
            )
        );
        _add(
            "IdentityRegistry.grantRole",
            address(ids),
            abi.encodeCall(IAccessControl.grantRole, (ids.REGISTRAR_ROLE(), newcomer)),
            tl,
            granted
        );
    }

    function _assetEntries() internal {
        address tl = address(timelock);
        address newcomer = makeAddr("newcomer");
        bytes32 granted = IAccessControl.RoleGranted.selector;
        // AssetRegistry
        _add(
            "AssetRegistry.registerAsset",
            address(registry),
            abi.encodeCall(
                AssetRegistry.registerAsset, (NEW_ASSET, uint64(block.timestamp + 730 days), uint16(250))
            ),
            tl,
            AssetRegistry.AssetRegistered.selector
        );
        bytes memory reg = abi.encodeCall(
            AssetRegistry.registerAsset, (NEW_ASSET, uint64(block.timestamp + 730 days), uint16(250))
        );
        _addPrep(
            "AssetRegistry.setEligible",
            address(registry),
            abi.encodeCall(AssetRegistry.setEligible, (NEW_ASSET, false)),
            tl,
            AssetRegistry.AssetEligibilityChanged.selector,
            tl,
            address(registry),
            reg
        );
        _addPrep(
            "AssetRegistry.setHaircut",
            address(registry),
            abi.encodeCall(AssetRegistry.setHaircut, (NEW_ASSET, uint16(500))),
            tl,
            AssetRegistry.AssetHaircutChanged.selector,
            tl,
            address(registry),
            reg
        );
        _add(
            "AssetRegistry.grantRole",
            address(registry),
            abi.encodeCall(IAccessControl.grantRole, (registry.ASSET_MANAGER_ROLE(), newcomer)),
            tl,
            granted
        );
    }

    function _reserveEntries() internal {
        address tl = address(timelock);
        address newcomer = makeAddr("newcomer");
        bytes32 granted = IAccessControl.RoleGranted.selector;
        // ReserveVerification
        _add(
            "ReserveVerification.setCustodianSigner",
            address(rv),
            abi.encodeCall(ReserveVerification.setCustodianSigner, (newcomer)),
            tl,
            ReserveVerification.CustodianSignerChanged.selector
        );
        _add(
            "ReserveVerification.setFreshnessWindow",
            address(rv),
            abi.encodeCall(ReserveVerification.setFreshnessWindow, (uint64(12 hours))),
            tl,
            ReserveVerification.FreshnessWindowChanged.selector
        );
        _add(
            "ReserveVerification.grantRole",
            address(rv),
            abi.encodeCall(IAccessControl.grantRole, (rv.RESERVE_ADMIN_ROLE(), newcomer)),
            tl,
            granted
        );
    }

    function _quorumEntries() internal {
        address q = address(quorum);
        address newcomer = makeAddr("newcomer");
        // ApprovalQuorum (self-governed). execute() itself is covered by SIG-SC-01..22.
        _add(
            "ApprovalQuorum.addApprover",
            q,
            abi.encodeCall(ApprovalQuorum.addApprover, (newcomer)),
            q,
            ApprovalQuorum.ApproverAdded.selector
        );
        _add(
            "ApprovalQuorum.removeApprover",
            q,
            abi.encodeCall(ApprovalQuorum.removeApprover, (approver3)),
            q,
            ApprovalQuorum.ApproverRemoved.selector
        );
        _add(
            "ApprovalQuorum.addRequester",
            q,
            abi.encodeCall(ApprovalQuorum.addRequester, (newcomer)),
            q,
            ApprovalQuorum.RequesterAdded.selector
        );
        _add(
            "ApprovalQuorum.removeRequester",
            q,
            abi.encodeCall(ApprovalQuorum.removeRequester, (issuer2)),
            q,
            ApprovalQuorum.RequesterRemoved.selector
        );
        _add(
            "ApprovalQuorum.setThreshold",
            q,
            abi.encodeCall(ApprovalQuorum.setThreshold, (3)),
            q,
            ApprovalQuorum.ThresholdChanged.selector
        );
        _add(
            "ApprovalQuorum.setTargetAllowed",
            q,
            abi.encodeCall(ApprovalQuorum.setTargetAllowed, (address(rv), true)),
            q,
            ApprovalQuorum.TargetAllowed.selector
        );
        entries.push(
            Entry(
                "ApprovalQuorum.cancelNonce",
                q,
                abi.encodeCall(ApprovalQuorum.cancelNonce, (99)),
                issuer,
                issuer2,
                ApprovalQuorum.NonceCancelled.selector,
                address(0),
                address(0),
                ""
            )
        );
    }

    function _configEntries() internal {
        address tl = address(timelock);
        address newcomer = makeAddr("newcomer");
        bytes32 granted = IAccessControl.RoleGranted.selector;
        // ProgrammeConfig (UUPS proxy)
        _add(
            "ProgrammeConfig.setTerms",
            address(config),
            abi.encodeCall(
                ProgrammeConfig.setTerms, (uint16(500), uint64(block.timestamp + 365 days), keccak256("v2"))
            ),
            tl,
            ProgrammeConfig.TermsChanged.selector
        );
        _add(
            "ProgrammeConfig.publishNotice",
            address(config),
            abi.encodeCall(ProgrammeConfig.publishNotice, (keccak256("notice"))),
            issuer,
            ProgrammeConfig.NoticePublished.selector
        );
        _add(
            "ProgrammeConfig.upgradeToAndCall",
            address(config),
            abi.encodeCall(UUPSUpgradeable.upgradeToAndCall, (address(v2), "")),
            tl,
            IERC1967.Upgraded.selector
        );
        _add(
            "ProgrammeConfig.grantRole",
            address(config),
            abi.encodeCall(IAccessControl.grantRole, (config.ISSUER_ROLE(), newcomer)),
            tl,
            granted
        );
    }

    function _timelockEntries() internal {
        address tl = address(timelock);
        address q = address(quorum);
        address newcomer = makeAddr("newcomer");
        bytes32 granted = IAccessControl.RoleGranted.selector;
        // TimelockController
        bytes memory inner = abi.encodeCall(RWAToken.unpause, ());
        bytes memory sched = abi.encodeCall(
            TimelockController.schedule, (address(token), 0, inner, bytes32(0), bytes32("m"), MIN_DELAY)
        );
        _add("TimelockController.schedule", tl, sched, q, TimelockController.CallScheduled.selector);
        bytes32 opId = timelock.hashOperation(address(token), 0, inner, bytes32(0), bytes32("m"));
        _addPrep(
            "TimelockController.cancel",
            tl,
            abi.encodeCall(TimelockController.cancel, (opId)),
            q,
            TimelockController.Cancelled.selector,
            q,
            tl,
            sched
        );
        _add(
            "TimelockController.updateDelay",
            tl,
            abi.encodeCall(TimelockController.updateDelay, (3 days)),
            tl,
            TimelockController.MinDelayChange.selector
        );
        _add(
            "TimelockController.grantRole",
            tl,
            abi.encodeCall(IAccessControl.grantRole, (timelock.CANCELLER_ROLE(), newcomer)),
            tl,
            granted
        );
    }

    function _isAuthorisationError(bytes memory ret) internal pure returns (bool) {
        if (ret.length < 4) return false;
        bytes4 sel = bytes4(ret);
        return sel == IAccessControl.AccessControlUnauthorizedAccount.selector
            || sel == ApprovalQuorum.ApprovalQuorum__OnlySelf.selector
            || sel == ApprovalQuorum.ApprovalQuorum__NotRequester.selector
            || sel == TimelockController.TimelockUnauthorizedCaller.selector
            || sel == IdentityRegistry.IdentityRegistry__IssuerNotTrusted.selector
            || sel == IdentityRegistry.IdentityRegistry__NotAuthorisedToRevoke.selector;
    }

    /// RBAC-SC-01: every privileged function x every actor (AC-02, CTL-01, CTL-41).
    function test_RBAC_SC_01_EveryRoleTimesEveryPrivilegedFunction() public {
        uint256 calls;
        for (uint256 e = 0; e < entries.length; ++e) {
            for (uint256 a = 0; a < actors.length; ++a) {
                uint256 snap = vm.snapshotState();
                _check(entries[e], actors[a]);
                vm.revertToState(snap);
                ++calls;
            }
        }
        assertEq(calls, entries.length * actors.length);
        emit log_named_uint("privileged functions", entries.length);
        emit log_named_uint("actors", actors.length);
        emit log_named_uint("calls checked", calls);
    }

    function _check(Entry memory en, address actor) internal {
        if (en.prepActor != address(0)) {
            vm.prank(en.prepActor);
            (bool prepOk,) = en.prepTarget.call(en.prepData);
            assertTrue(prepOk, string.concat(en.name, ": preparation failed"));
        }
        vm.recordLogs();
        vm.prank(actor);
        (bool ok, bytes memory ret) = en.target.call(en.data);
        Vm.Log[] memory logs = vm.getRecordedLogs();
        if (actor == en.allowed || (en.allowed2 != address(0) && actor == en.allowed2)) {
            assertTrue(ok, string.concat(en.name, ": authorised holder was refused"));
            assertGt(
                _logsWithTopic(logs, en.target, en.eventTopic),
                0,
                string.concat(en.name, ": no security event emitted (CTL-41)")
            );
        } else {
            assertFalse(ok, string.concat(en.name, ": UNAUTHORISED CALL SUCCEEDED"));
            assertTrue(
                _isAuthorisationError(ret), string.concat(en.name, ": refused for a non-authorisation reason")
            );
        }
    }

    /// RBAC-SC-02: the auditor and the (future) oracle operator have no write access anywhere today, and every
    ///             non-governance actor is authorised for at most the functions of its own lab role.
    function test_RBAC_SC_02_ReadOnlyActorsHoldNothing() public view {
        for (uint256 e = 0; e < entries.length; ++e) {
            assertTrue(entries[e].allowed != auditor && entries[e].allowed2 != auditor);
            assertTrue(entries[e].allowed != oracleOperator && entries[e].allowed2 != oracleOperator);
            assertTrue(entries[e].allowed != address(this), "deployer keeps no privilege");
            assertTrue(
                entries[e].allowed != approver1 && entries[e].allowed != approver2
                    && entries[e].allowed != approver3,
                "approvers act only collectively, through the quorum"
            );
        }
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Vm} from "forge-std/Test.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {LifecycleFixture} from "./LifecycleFixture.sol";
import {NavOracle} from "../../src/oracle/NavOracle.sol";
import {LabCash} from "../../src/settlement/LabCash.sol";
import {RedemptionQueue} from "../../src/vault/RedemptionQueue.sol";
import {BridgeEndpoint} from "../../src/bridge/BridgeEndpoint.sol";
import {BridgedRWAToken} from "../../src/bridge/BridgedRWAToken.sol";

/// @notice Module 05 role matrix extended to the Phase 4 contracts (Modules 06-08) on both lab chains.
///         Every privileged function is called by EVERY actor: the holder(s) listed in
///         05-access-control/role-matrix.yaml must succeed and emit the security event; everyone else must be
///         refused with an authorisation error. RM-PY-05 checks that every matrix function appears here.
///         Test IDs RBAC-SC-03 (matrix), RBAC-SC-04 (actor coverage).
contract LifecycleRoleMatrixTest is LifecycleFixture {
    struct Entry {
        string name;
        uint256 chain;
        address target;
        bytes data;
        address allowed;
        address allowed2;
        bytes32 eventTopic;
        address prepActor;
        address prepTarget;
        bytes prepData;
    }

    Entry[] internal entries;
    address[] internal actors;
    BridgeEndpoint internal freshA; // peer not yet set: the only state in which setPeer can succeed
    BridgeEndpoint internal freshB;

    function setUp() public {
        _deployLifecycle();
        _issue(alice, 10_000e6);
        _fundQueue(1_000_000e6);
        _publishNav(NAV_1);
        vm.prank(alice);
        token.approve(address(queue), type(uint256).max);
        _allowOnB(alice);
        address[] memory att = new address[](3);
        att[0] = vm.addr(attester1Pk);
        att[1] = vm.addr(attester2Pk);
        att[2] = vm.addr(attester3Pk);
        freshA = new BridgeEndpoint(
            address(timelock),
            pauser,
            BridgeEndpoint.Mode.Lock,
            address(token),
            CHAIN_B,
            address(0),
            att,
            2,
            1e12
        );
        vm.chainId(CHAIN_B);
        freshB = new BridgeEndpoint(
            address(b.timelock),
            pauser,
            BridgeEndpoint.Mode.Burn,
            address(b.token),
            CHAIN_A,
            address(0),
            att,
            2,
            1e12
        );
        vm.chainId(CHAIN_A);
        vm.warp(vm.getBlockTimestamp() + 1);

        actors = [
            address(timelock),
            address(quorum),
            address(b.timelock),
            address(b.quorum),
            address(b.endpoint),
            address(queue),
            issuer,
            approver1,
            burner,
            pauser,
            complianceOfficer,
            registrar,
            auditor,
            oracleOperator,
            settler,
            cashAgent,
            chainBCompliance,
            vm.addr(attester1Pk),
            address(this),
            attacker
        ];
        _oracleEntries();
        _redemptionEntries();
        _bridgeEntries();
        _bridgedTokenEntries();
    }

    function _add(
        string memory name,
        uint256 chain,
        address target,
        bytes memory data,
        address a1,
        address a2,
        bytes32 t
    ) internal {
        entries.push(Entry(name, chain, target, data, a1, a2, t, address(0), address(0), ""));
    }

    function _addPrep(
        string memory name,
        uint256 chain,
        address target,
        bytes memory data,
        address allowed,
        bytes32 topic,
        address prepActor,
        bytes memory prepData
    ) internal {
        entries.push(
            Entry(name, chain, target, data, allowed, address(0), topic, prepActor, target, prepData)
        );
    }

    function _oracleEntries() internal {
        address tl = address(timelock);
        uint64 nowTs = uint64(vm.getBlockTimestamp());
        _add(
            "NavOracle.publish",
            CHAIN_A,
            address(oracle),
            abi.encodeCall(NavOracle.publish, (navRound + 1, 0.986e18, 18, nowTs)),
            oracleOperator,
            address(0),
            NavOracle.NavAccepted.selector
        );
        _addPrep(
            "NavOracle.resetCircuitBreaker",
            CHAIN_A,
            address(oracle),
            abi.encodeCall(NavOracle.resetCircuitBreaker, (0.9e18, nowTs)),
            tl,
            NavOracle.CircuitBreakerReset.selector,
            oracleOperator,
            abi.encodeCall(NavOracle.publish, (navRound + 1, 0.9e18, 18, nowTs)) // -8.6 %: trips the breaker
        );
        _add(
            "NavOracle.setConfig",
            CHAIN_A,
            address(oracle),
            abi.encodeCall(NavOracle.setConfig, (0.6e18, 1.4e18, 300, 2 days)),
            tl,
            address(0),
            NavOracle.BoundsChanged.selector
        );
        _add(
            "NavOracle.grantRole",
            CHAIN_A,
            address(oracle),
            abi.encodeCall(
                IAccessControl.grantRole, (oracle.ORACLE_OPERATOR_ROLE(), makeAddr("newOperator"))
            ),
            tl,
            address(0),
            IAccessControl.RoleGranted.selector
        );
        _add(
            "LabCash.mint",
            CHAIN_A,
            address(cash),
            abi.encodeCall(LabCash.mint, (alice, 1e6)),
            cashAgent,
            address(0),
            IERC20.Transfer.selector
        );
    }

    function _redemptionEntries() internal {
        address tl = address(timelock);
        bytes memory request = abi.encodeCall(RedemptionQueue.requestRedeem, (1_000e6, alice));
        _addPrep(
            "RedemptionQueue.approve",
            CHAIN_A,
            address(queue),
            abi.encodeCall(RedemptionQueue.approve, (1)),
            settler,
            RedemptionQueue.RedeemApproved.selector,
            alice,
            request
        );
        _addPrep(
            "RedemptionQueue.reject",
            CHAIN_A,
            address(queue),
            abi.encodeCall(RedemptionQueue.reject, (1)),
            settler,
            RedemptionQueue.RedeemRejected.selector,
            alice,
            request
        );
        _add(
            "RedemptionQueue.setDailyCap",
            CHAIN_A,
            address(queue),
            abi.encodeCall(RedemptionQueue.setDailyCap, (3_000_000e6)),
            tl,
            address(0),
            RedemptionQueue.DailyCapChanged.selector
        );
        _add(
            "RedemptionQueue.grantRole",
            CHAIN_A,
            address(queue),
            abi.encodeCall(IAccessControl.grantRole, (queue.SETTLER_ROLE(), makeAddr("newSettler"))),
            tl,
            address(0),
            IAccessControl.RoleGranted.selector
        );
    }

    function _endpointAdminEntries(
        string memory prefix,
        uint256 chain,
        BridgeEndpoint e,
        BridgeEndpoint fresh,
        address admin
    ) internal {
        _add(
            string.concat(prefix, "BridgeEndpoint.setPeer"),
            chain,
            address(fresh),
            abi.encodeCall(BridgeEndpoint.setPeer, (makeAddr("peer"))),
            admin,
            address(0),
            BridgeEndpoint.PeerSet.selector
        );
        _add(
            string.concat(prefix, "BridgeEndpoint.setAttester"),
            chain,
            address(e),
            abi.encodeCall(BridgeEndpoint.setAttester, (makeAddr("newAttester"), true)),
            admin,
            address(0),
            BridgeEndpoint.AttesterSet.selector
        );
        _add(
            string.concat(prefix, "BridgeEndpoint.setThreshold"),
            chain,
            address(e),
            abi.encodeCall(BridgeEndpoint.setThreshold, (3)),
            admin,
            address(0),
            BridgeEndpoint.ThresholdChanged.selector
        );
        _add(
            string.concat(prefix, "BridgeEndpoint.setMaxPerMessage"),
            chain,
            address(e),
            abi.encodeCall(BridgeEndpoint.setMaxPerMessage, (500_000e6)),
            admin,
            address(0),
            BridgeEndpoint.MaxPerMessageChanged.selector
        );
        _add(
            string.concat(prefix, "BridgeEndpoint.pause"),
            chain,
            address(e),
            abi.encodeWithSignature("pause()"),
            pauser,
            address(0),
            Pausable.Paused.selector
        );
        _addPrep(
            string.concat(prefix, "BridgeEndpoint.unpause"),
            chain,
            address(e),
            abi.encodeWithSignature("unpause()"),
            admin,
            Pausable.Unpaused.selector,
            pauser,
            abi.encodeWithSignature("pause()")
        );
    }

    function _bridgeEntries() internal {
        _endpointAdminEntries("", CHAIN_A, endpointA, freshA, address(timelock));
        _endpointAdminEntries("ChainB:", CHAIN_B, b.endpoint, freshB, address(b.timelock));
    }

    function _bridgedTokenEntries() internal {
        address ep = address(b.endpoint);
        _add(
            "BridgedRWAToken.mint",
            CHAIN_B,
            address(b.token),
            abi.encodeCall(BridgedRWAToken.mint, (alice, 1e6)),
            ep,
            address(0),
            IERC20.Transfer.selector
        );
        _addPrep(
            "BridgedRWAToken.burn",
            CHAIN_B,
            address(b.token),
            abi.encodeCall(BridgedRWAToken.burn, (alice, 1e6)),
            ep,
            IERC20.Transfer.selector,
            ep,
            abi.encodeCall(BridgedRWAToken.mint, (alice, 1e6))
        );
        _add(
            "BridgedRWAToken.setAllowed",
            CHAIN_B,
            address(b.token),
            abi.encodeCall(BridgedRWAToken.setAllowed, (bob, true)),
            chainBCompliance,
            address(0),
            BridgedRWAToken.AllowListChanged.selector
        );
        _add(
            "BridgedRWAToken.pause",
            CHAIN_B,
            address(b.token),
            abi.encodeWithSignature("pause()"),
            pauser,
            address(0),
            Pausable.Paused.selector
        );
        _addPrep(
            "BridgedRWAToken.unpause",
            CHAIN_B,
            address(b.token),
            abi.encodeWithSignature("unpause()"),
            address(b.timelock),
            Pausable.Unpaused.selector,
            pauser,
            abi.encodeWithSignature("pause()")
        );
    }

    /// RBAC-SC-03: every Phase 4 privileged function x every actor, on its own chain (AC-02, CTL-01, CTL-41).
    function test_RBAC_SC_03_EveryActorTimesEveryLifecycleFunction() public {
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
        vm.chainId(en.chain);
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
                ret.length >= 4 && bytes4(ret) == IAccessControl.AccessControlUnauthorizedAccount.selector,
                string.concat(en.name, ": refused for a non-authorisation reason")
            );
        }
        vm.chainId(CHAIN_A);
    }

    /// RBAC-SC-04: read-only and signature-only actors hold no write access; the deployer keeps none.
    function test_RBAC_SC_04_NoPrivilegeForAuditorAttesterOrDeployer() public view {
        for (uint256 e = 0; e < entries.length; ++e) {
            address[2] memory h = [entries[e].allowed, entries[e].allowed2];
            for (uint256 i = 0; i < 2; ++i) {
                assertTrue(h[i] != auditor && h[i] != address(this) && h[i] != vm.addr(attester1Pk));
                assertTrue(h[i] != approver1, "approvers act only collectively, through the quorum");
            }
        }
    }
}

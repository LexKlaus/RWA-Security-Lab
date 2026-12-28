// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {GovernedFixture} from "./GovernedFixture.sol";
import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";
import {SeparationOfDuties} from "../../src/governance/SeparationOfDuties.sol";

/// @notice Module 05 - governance timelock (CTL-06), and the Phase 2 carry-overs that now run through it:
///         custodian signer rotation, freshness window and wallet recovery (CTL-37). Test IDs GOV-SC-xx.
contract TimelockTest is GovernedFixture {
    function setUp() public {
        _deployGoverned();
        _attest(1_000_000e6);
    }

    /// GOV-SC-01: after deployment no externally owned account holds an admin role anywhere; the timelock does.
    function test_GOV_SC_01_NoEoaAdminAfterDeployment() public view {
        bytes32 admin = 0x00;
        address[5] memory acl =
            [address(token), address(rv), address(ids), address(compliance), address(registry)];
        address[14] memory people = [
            address(this),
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
            attacker
        ];
        for (uint256 i = 0; i < acl.length; ++i) {
            assertTrue(IAccessControl(acl[i]).hasRole(admin, address(timelock)), "timelock is admin");
            assertFalse(IAccessControl(acl[i]).hasRole(admin, address(quorum)), "quorum is not admin");
            for (uint256 j = 0; j < people.length; ++j) {
                assertFalse(IAccessControl(acl[i]).hasRole(admin, people[j]), "no EOA admin");
            }
        }
        assertTrue(config.hasRole(admin, address(timelock)));
        assertFalse(config.hasRole(admin, address(this)));
        // The timelock administers itself; the deployer gave up its temporary admin role.
        assertTrue(timelock.hasRole(admin, address(timelock)));
        assertFalse(timelock.hasRole(admin, address(this)));
        assertTrue(timelock.hasRole(timelock.PROPOSER_ROLE(), address(quorum)));
        assertTrue(timelock.hasRole(timelock.CANCELLER_ROLE(), address(quorum)));
        assertTrue(timelock.hasRole(timelock.EXECUTOR_ROLE(), address(0)));
        assertEq(timelock.getMinDelay(), MIN_DELAY);
    }

    /// GOV-SC-02: a scheduled change cannot execute one second early, and executes after the delay.
    function test_GOV_SC_02_ExecutesOnlyAfterDelay() public {
        bytes memory data = abi.encodeCall(ReserveVerification.setFreshnessWindow, (uint64(12 hours)));
        bytes32 salt = keccak256("GOV-SC-02");
        _schedule(address(rv), data, salt);
        bytes32 id = timelock.hashOperation(address(rv), 0, data, bytes32(0), salt);
        assertTrue(timelock.isOperationPending(id));

        vm.warp(vm.getBlockTimestamp() + MIN_DELAY - 1);
        vm.expectPartialRevert(TimelockController.TimelockUnexpectedOperationState.selector);
        timelock.execute(address(rv), 0, data, bytes32(0), salt);

        vm.warp(vm.getBlockTimestamp() + 1);
        vm.expectEmit(address(rv));
        emit ReserveVerification.FreshnessWindowChanged(1 days, 12 hours);
        vm.prank(attacker); // executor role is open: the content was fixed when it was approved and scheduled
        timelock.execute(address(rv), 0, data, bytes32(0), salt);
        assertEq(rv.freshnessWindow(), 12 hours);
        assertTrue(timelock.isOperationDone(id));
    }

    /// GOV-SC-03: a scheduled change can be cancelled (by the quorum) during the delay and then never executes.
    function test_GOV_SC_03_CancelDuringDelay() public {
        bytes memory data = abi.encodeCall(ReserveVerification.setCustodianSigner, (attacker));
        bytes32 salt = keccak256("GOV-SC-03");
        _schedule(address(rv), data, salt);
        bytes32 id = timelock.hashOperation(address(rv), 0, data, bytes32(0), salt);
        _quorumExec(address(timelock), abi.encodeCall(TimelockController.cancel, (id)));
        vm.warp(vm.getBlockTimestamp() + MIN_DELAY);
        vm.expectPartialRevert(TimelockController.TimelockUnexpectedOperationState.selector);
        timelock.execute(address(rv), 0, data, bytes32(0), salt);
        assertEq(rv.custodianSigner(), custodianSigner);
    }

    /// GOV-SC-04: only the quorum can schedule or cancel; approvers and the issuer acting alone cannot.
    function test_GOV_SC_04_OnlyQuorumSchedules() public {
        bytes memory data = abi.encodeCall(RWAToken.unpause, ());
        address[4] memory nope = [approver1, issuer, pauser, attacker];
        bytes32 proposerRole = timelock.PROPOSER_ROLE(); // read before vm.prank, which applies to the next call
        for (uint256 i = 0; i < nope.length; ++i) {
            vm.prank(nope[i]);
            vm.expectRevert(
                abi.encodeWithSelector(
                    IAccessControl.AccessControlUnauthorizedAccount.selector, nope[i], proposerRole
                )
            );
            timelock.schedule(address(token), 0, data, bytes32(0), bytes32(0), MIN_DELAY);
        }
    }

    /// GOV-SC-05: the delay cannot be shortened directly, nor scheduled below the current minimum; a reduction is
    ///            itself subject to the current delay.
    function test_GOV_SC_05_DelayCannotBeReducedWithoutDelay() public {
        vm.prank(address(quorum));
        vm.expectRevert(
            abi.encodeWithSelector(TimelockController.TimelockUnauthorizedCaller.selector, address(quorum))
        );
        timelock.updateDelay(0);

        bytes memory data = abi.encodeCall(TimelockController.updateDelay, (1 hours));
        // Scheduling with a delay shorter than the minimum is refused.
        bytes memory shortSchedule = abi.encodeCall(
            TimelockController.schedule, (address(timelock), 0, data, bytes32(0), bytes32(0), 1 hours)
        );
        uint256 nonce = nextNonce++;
        bytes[] memory sigs = _approvals(
            quorum,
            address(timelock),
            shortSchedule,
            issuer,
            nonce,
            _deadline(),
            _pks(approver1Pk, approver2Pk)
        );
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(TimelockController.TimelockInsufficientDelay.selector, 1 hours, MIN_DELAY)
        );
        quorum.execute(address(timelock), shortSchedule, nonce, _deadline(), sigs);

        // Properly scheduled, the reduction takes the full current delay.
        _govern(address(timelock), data, keccak256("GOV-SC-05"));
        assertEq(timelock.getMinDelay(), 1 hours);
    }

    /// GOV-SC-06 (CTL-37 carry-over): custodian signer rotation goes through quorum + timelock; afterwards the old
    ///            key's attestations are refused and the new key's accepted.
    function test_GOV_SC_06_CustodianSignerRotationTimelocked() public {
        uint256 newPk = uint256(keccak256("rwa-lab:simulated-custodian-signing-key:v2"));
        address newSigner = vm.addr(newPk);
        bytes32 reserveAdmin = rv.RESERVE_ADMIN_ROLE();
        vm.prank(custodianSigner);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, custodianSigner, reserveAdmin
            )
        );
        rv.setCustodianSigner(newSigner);

        _govern(
            address(rv),
            abi.encodeCall(ReserveVerification.setCustodianSigner, (newSigner)),
            keccak256("rotate")
        );
        assertEq(rv.custodianSigner(), newSigner);

        ReserveVerification.Attestation memory a = ReserveVerification.Attestation({
            sequence: attSeq + 1,
            asOf: uint64(vm.getBlockTimestamp()),
            recordCount: 5,
            merkleRoot: keccak256("root-after-rotation"),
            eligibleReserveValue: 2_000_000e6
        });
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(custodianPk, rv.attestationDigest(a));
        vm.expectRevert(
            abi.encodeWithSelector(
                ReserveVerification.ReserveVerification__InvalidSigner.selector, custodianSigner
            )
        );
        rv.submitAttestation(a, abi.encodePacked(r, s, v));
        (v, r, s) = vm.sign(newPk, rv.attestationDigest(a));
        rv.submitAttestation(a, abi.encodePacked(r, s, v));
    }

    /// GOV-SC-07 (CTL-37 complete): compliance proposes a recovery; execution needs M-of-N approval and the timelock
    ///            delay; no individual recovery agent exists any more.
    function test_GOV_SC_07_RecoveryRequiresQuorumAndTimelock() public {
        _onboard(aliceNewWallet, ALICE_REF);
        _quorumExec(address(token), abi.encodeCall(RWAToken.mint, (alice, 10e6)));
        vm.prank(complianceOfficer);
        uint256 id = token.proposeRecovery(alice, aliceNewWallet);

        bytes32 recoveryAgent = token.RECOVERY_AGENT_ROLE();
        vm.prank(complianceOfficer);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, complianceOfficer, recoveryAgent
            )
        );
        token.executeRecovery(id);

        _govern(address(token), abi.encodeCall(RWAToken.executeRecovery, (id)), keccak256("recover-1"));
        assertEq(token.balanceOf(aliceNewWallet), 10e6);
        assertTrue(token.frozen(alice));
    }

    /// GOV-SC-08: granting MINTER to an EOA needs quorum + delay; and even the timelock cannot give itself a role
    ///            that conflicts with its admin role (SoD holds inside governance too).
    function test_GOV_SC_08_RoleGrantsTimelockedAndSodEnforced() public {
        bytes32 minterRole = token.MINTER_ROLE();
        vm.prank(approver1);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, approver1, bytes32(0)
            )
        );
        token.grantRole(minterRole, approver1);

        bytes memory selfMint = abi.encodeCall(IAccessControl.grantRole, (minterRole, address(timelock)));
        bytes32 salt = keccak256("self-mint");
        _schedule(address(token), selfMint, salt);
        vm.warp(vm.getBlockTimestamp() + MIN_DELAY);
        vm.expectRevert(
            abi.encodeWithSelector(
                SeparationOfDuties.SeparationOfDuties__ConflictingRole.selector,
                address(timelock),
                minterRole,
                bytes32(0)
            )
        );
        timelock.execute(address(token), 0, selfMint, bytes32(0), salt);
    }

    /// GOV-SC-09: a timelocked operation runs exactly once.
    function test_GOV_SC_09_OperationRunsOnce() public {
        bytes memory data = abi.encodeCall(ReserveVerification.setFreshnessWindow, (uint64(6 hours)));
        bytes32 salt = keccak256("once");
        _govern(address(rv), data, salt);
        vm.expectPartialRevert(TimelockController.TimelockUnexpectedOperationState.selector);
        timelock.execute(address(rv), 0, data, bytes32(0), salt);
    }
}

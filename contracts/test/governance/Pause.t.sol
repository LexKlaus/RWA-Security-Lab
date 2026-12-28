// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {GovernedFixture} from "./GovernedFixture.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";

/// @notice Module 05 - emergency pause with an independent pauser (CTL-07). Test IDs PAU-SC-xx.
contract PauseTest is GovernedFixture {
    function setUp() public {
        _deployGoverned();
        _attest(1_000_000e6);
        _quorumExec(address(token), abi.encodeCall(RWAToken.mint, (alice, 100e6)));
    }

    /// PAU-SC-01: the pauser halts the token at once, with an attributable event.
    function test_PAU_SC_01_PauserPausesImmediately() public {
        vm.expectEmit(address(token));
        emit Pausable.Paused(pauser);
        vm.prank(pauser);
        token.pause();
        assertTrue(token.paused());
    }

    /// PAU-SC-02: while paused, transfers, issuance (even fully approved), redemption burns and recovery all stop.
    function test_PAU_SC_02_PauseBlocksEveryBalanceChange() public {
        vm.prank(pauser);
        token.pause();

        vm.prank(alice);
        vm.expectRevert(Pausable.EnforcedPause.selector);
        token.transfer(bob, 1e6);

        uint256 nonce = nextNonce++;
        bytes memory mint = abi.encodeCall(RWAToken.mint, (bob, 1e6));
        bytes[] memory sigs = _approvals(
            quorum, address(token), mint, issuer, nonce, _deadline(), _pks(approver1Pk, approver2Pk)
        );
        vm.prank(issuer);
        vm.expectRevert(Pausable.EnforcedPause.selector);
        quorum.execute(address(token), mint, nonce, _deadline(), sigs);

        vm.prank(burner);
        vm.expectRevert(Pausable.EnforcedPause.selector);
        token.burn(alice, 1e6);

        _onboard(aliceNewWallet, ALICE_REF);
        vm.prank(complianceOfficer);
        uint256 id = token.proposeRecovery(alice, aliceNewWallet);
        bytes memory exec = abi.encodeCall(RWAToken.executeRecovery, (id));
        _schedule(address(token), exec, keccak256("paused-recovery"));
        vm.warp(vm.getBlockTimestamp() + MIN_DELAY);
        vm.expectRevert(Pausable.EnforcedPause.selector);
        timelock.execute(address(token), 0, exec, bytes32(0), keccak256("paused-recovery"));
    }

    /// PAU-SC-03: the pauser cannot unpause; nor can anyone else directly. Unpause = quorum + timelock delay.
    function test_PAU_SC_03_UnpauseNeedsGovernance() public {
        vm.prank(pauser);
        token.pause();
        address[4] memory nope = [pauser, approver1, issuer, complianceOfficer];
        for (uint256 i = 0; i < nope.length; ++i) {
            vm.prank(nope[i]);
            vm.expectRevert(
                abi.encodeWithSelector(
                    IAccessControl.AccessControlUnauthorizedAccount.selector, nope[i], bytes32(0)
                )
            );
            token.unpause();
        }
        _govern(address(token), abi.encodeCall(RWAToken.unpause, ()), keccak256("unpause"));
        assertFalse(token.paused());
        vm.prank(alice);
        token.transfer(bob, 1e6);
    }

    /// PAU-SC-04: nobody except the pauser can pause (abuse of pause, TM-020).
    function test_PAU_SC_04_OnlyPauserPauses() public {
        bytes32 pauserRole = token.PAUSER_ROLE();
        address[4] memory nope = [attacker, complianceOfficer, address(timelock), address(quorum)];
        for (uint256 i = 0; i < nope.length; ++i) {
            vm.prank(nope[i]);
            vm.expectRevert(
                abi.encodeWithSelector(
                    IAccessControl.AccessControlUnauthorizedAccount.selector, nope[i], pauserRole
                )
            );
            token.pause();
        }
    }

    /// PAU-SC-05: a misbehaving pauser can be replaced through governance (revoke + grant to a new key).
    function test_PAU_SC_05_PauserReplaceableByGovernance() public {
        address newPauser = makeAddr("newPauser");
        bytes32 pauserRole = token.PAUSER_ROLE();
        _govern(
            address(token),
            abi.encodeCall(IAccessControl.revokeRole, (pauserRole, pauser)),
            keccak256("revoke")
        );
        _govern(
            address(token),
            abi.encodeCall(IAccessControl.grantRole, (pauserRole, newPauser)),
            keccak256("grant")
        );
        vm.prank(pauser);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, pauser, pauserRole
            )
        );
        token.pause();
        vm.prank(newPauser);
        token.pause();
        assertTrue(token.paused());
    }
}

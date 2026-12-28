// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {LabFixture} from "../utils/LabFixture.sol";
import {SeparationOfDuties} from "../../src/governance/SeparationOfDuties.sol";

/// @notice Module 05 - separation of duties inside the token (CTL-02). Test IDs SOD-SC-xx. Uses the Phase 2 fixture,
///         where an EOA admin can try grants without a timelock, so the SoD check itself is what is tested.
contract SeparationOfDutiesTest is LabFixture {
    bytes32[6] internal roles;

    function setUp() public {
        _deploySystem();
        roles = [
            bytes32(0),
            token.MINTER_ROLE(),
            token.BURNER_ROLE(),
            token.PAUSER_ROLE(),
            token.COMPLIANCE_ROLE(),
            token.RECOVERY_AGENT_ROLE()
        ];
    }

    function _expectConflict(address account, bytes32 role, bytes32 held) internal {
        vm.prank(admin);
        vm.expectRevert(
            abi.encodeWithSelector(
                SeparationOfDuties.SeparationOfDuties__ConflictingRole.selector, account, role, held
            )
        );
        token.grantRole(role, account);
    }

    /// SOD-SC-01: the minter cannot be made administrator, and the administrator cannot be made minter.
    function test_SOD_SC_01_AdminAndMinterExclusive() public {
        _expectConflict(minter, bytes32(0), token.MINTER_ROLE());
        _expectConflict(admin, token.MINTER_ROLE(), bytes32(0));
    }

    /// SOD-SC-02: one key cannot both create supply and remove or move it (minter vs burner / recovery agent).
    function test_SOD_SC_02_MinterBurnerRecoveryExclusive() public {
        _expectConflict(minter, token.BURNER_ROLE(), token.MINTER_ROLE());
        _expectConflict(burner, token.MINTER_ROLE(), token.BURNER_ROLE());
        _expectConflict(minter, token.RECOVERY_AGENT_ROLE(), token.MINTER_ROLE());
    }

    /// SOD-SC-03: whoever proposes a recovery (compliance) cannot also execute it (recovery agent).
    function test_SOD_SC_03_ProposerAndExecutorOfRecoveryExclusive() public {
        _expectConflict(complianceOfficer, token.RECOVERY_AGENT_ROLE(), token.COMPLIANCE_ROLE());
        _expectConflict(recoveryAgent, token.COMPLIANCE_ROLE(), token.RECOVERY_AGENT_ROLE());
    }

    /// SOD-SC-04: the pauser cannot be the administrator (who alone can unpause).
    function test_SOD_SC_04_PauserIsNotAdmin() public {
        _expectConflict(pauser, bytes32(0), token.PAUSER_ROLE());
    }

    /// SOD-SC-05: roles that do not conflict can still be combined (the check is not a blanket ban).
    function test_SOD_SC_05_NonConflictingRolesAllowed() public {
        vm.startPrank(admin);
        token.grantRole(token.PAUSER_ROLE(), burner);
        token.grantRole(token.RECOVERY_AGENT_ROLE(), admin);
        vm.stopPrank();
        assertTrue(token.hasRole(token.PAUSER_ROLE(), burner));
        assertTrue(token.hasRole(token.RECOVERY_AGENT_ROLE(), admin));
    }

    /// SOD-SC-F1: for every pair of roles, conflicts are symmetric and a conflicting grant always reverts.
    function testFuzz_SOD_SC_F1_ConflictsSymmetricAndEnforced(uint8 i, uint8 j) public {
        bytes32 a = roles[bound(i, 0, 5)];
        bytes32 b = roles[bound(j, 0, 5)];
        assertEq(token.rolesConflict(a, b), token.rolesConflict(b, a));
        address fresh = makeAddr("fresh");
        vm.startPrank(admin);
        token.grantRole(a, fresh);
        (bool ok,) = address(token).call(abi.encodeWithSignature("grantRole(bytes32,address)", b, fresh));
        vm.stopPrank();
        assertEq(ok, a == b || !token.rolesConflict(a, b));
    }
}

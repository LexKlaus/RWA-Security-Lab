// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {GovernedFixture} from "../governance/GovernedFixture.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";
import {ApprovalQuorum} from "../../src/governance/ApprovalQuorum.sol";
import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";

/// @notice Random actors (including holders of every operational role and an attacker) call privileged functions
///         directly, without quorum or timelock. Governance must not move.
contract GovernanceHandler is Test {
    RWAToken internal token;
    ReserveVerification internal rv;
    ApprovalQuorum internal quorum;
    TimelockController internal timelock;
    address[] internal actors;
    uint256 public successfulPrivilegedCalls;

    constructor(
        RWAToken t,
        ReserveVerification r,
        ApprovalQuorum q,
        TimelockController tl,
        address[] memory a
    ) {
        (token, rv, quorum, timelock, actors) = (t, r, q, tl, a);
    }

    function _actor(uint256 seed) internal view returns (address) {
        return actors[seed % actors.length];
    }

    function grant(uint256 seed, uint8 roleSeed, address who) external {
        bytes32[6] memory roles = [
            bytes32(0),
            token.MINTER_ROLE(),
            token.BURNER_ROLE(),
            token.PAUSER_ROLE(),
            token.COMPLIANCE_ROLE(),
            token.RECOVERY_AGENT_ROLE()
        ];
        vm.prank(_actor(seed));
        try token.grantRole(roles[roleSeed % 6], who) {
            ++successfulPrivilegedCalls;
        } catch {}
    }

    function rotateSigner(uint256 seed, address who) external {
        vm.prank(_actor(seed));
        try rv.setCustodianSigner(who) {
            ++successfulPrivilegedCalls;
        } catch {}
    }

    function mint(uint256 seed, address to, uint256 amount) external {
        vm.prank(_actor(seed));
        try token.mint(to, bound(amount, 1, 1e12)) {
            ++successfulPrivilegedCalls;
        } catch {}
    }

    function addApprover(uint256 seed, address who) external {
        vm.prank(_actor(seed));
        try quorum.addApprover(who) {
            ++successfulPrivilegedCalls;
        } catch {}
    }

    function schedule(uint256 seed, bytes32 salt) external {
        vm.prank(_actor(seed));
        try timelock.schedule(
            address(token), 0, abi.encodeCall(RWAToken.unpause, ()), bytes32(0), salt, 2 days
        ) {
            ++successfulPrivilegedCalls;
        } catch {}
    }

    function warp(uint32 secs) external {
        vm.warp(vm.getBlockTimestamp() + secs);
    }
}

/// @notice INV-04..06 (Module 05).
contract GovernanceInvariantTest is GovernedFixture {
    GovernanceHandler internal handler;
    address internal originalSigner;

    function setUp() public {
        _deployGoverned();
        address[] memory a = new address[](10);
        (a[0], a[1], a[2], a[3], a[4]) = (approver1, approver2, issuer, burner, pauser);
        (a[5], a[6], a[7], a[8], a[9]) =
        (complianceOfficer, registrar, kycProvider, custodianSigner, attacker);
        handler = new GovernanceHandler(token, rv, quorum, timelock, a);
        originalSigner = rv.custodianSigner();
        targetContract(address(handler));
    }

    /// INV-04: DEFAULT_ADMIN_ROLE and MINTER_ROLE on the token stay exactly where governance put them.
    function invariant_INV_04_TokenGovernanceUnchanged() public view {
        assertTrue(token.hasRole(bytes32(0), address(timelock)));
        assertTrue(token.hasRole(token.MINTER_ROLE(), address(quorum)));
    }

    /// INV-05: no direct call by any single actor changes the custodian signer or the approver set.
    function invariant_INV_05_SignerAndApproversUnchanged() public view {
        assertEq(rv.custodianSigner(), originalSigner);
        assertEq(quorum.approverCount(), 3);
    }

    /// INV-06: no privileged call by a single actor ever succeeded, and supply is still zero.
    function invariant_INV_06_NoSingleActorPrivilegedSuccess() public view {
        assertEq(handler.successfulPrivilegedCalls(), 0);
        assertEq(token.totalSupply(), 0);
    }
}

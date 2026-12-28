// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {LifecycleFixture} from "../lifecycle/LifecycleFixture.sol";
import {BridgeEndpoint} from "../../src/bridge/BridgeEndpoint.sol";
import {BridgedRWAToken} from "../../src/bridge/BridgedRWAToken.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";

/// @notice Module 08 - two-chain bridge: lock-and-mint, burn-and-release, authentication, replay, conservation.
///         Test IDs BRG-SC-xx. Controls CTL-19, CTL-20.
contract BridgeEndpointTest is LifecycleFixture {
    uint256 internal constant AMOUNT = 10_000e6;

    function setUp() public {
        _deployLifecycle();
        _issue(alice, 100_000e6);
        _allowOnB(alice);
    }

    function _lock(address who, address to, uint256 amount)
        internal
        returns (BridgeEndpoint.Message memory m)
    {
        vm.chainId(CHAIN_A);
        vm.startPrank(who);
        token.approve(address(endpointA), amount);
        endpointA.send(to, amount);
        vm.stopPrank();
        m = _msgAtoB(endpointA.outboundNonce(), who, to, amount);
    }

    function _deliverB(BridgeEndpoint.Message memory m, uint256[] memory pks) internal returns (bytes32) {
        vm.chainId(CHAIN_B);
        bytes[] memory sigs = _attestations(b.endpoint, m, pks);
        return b.endpoint.receiveMessage(m, sigs);
    }

    function _conserved() internal view {
        assertEq(b.token.totalSupply(), endpointA.totalLocked(), "supply on B == tokens locked on A");
        assertEq(token.balanceOf(address(endpointA)), endpointA.totalLocked());
    }

    function test_BRG_SC_01_LockAndMintWithTwoOfThreeAttesters() public {
        uint256 supplyA = token.totalSupply();
        BridgeEndpoint.Message memory m = _lock(alice, alice, AMOUNT);
        bytes32 expectedId = endpointA.messageId(m);
        assertEq(endpointA.totalLocked(), AMOUNT);
        assertEq(token.totalSupply(), supplyA, "lock does not change supply on A");

        vm.chainId(CHAIN_B);
        bytes[] memory sigs = _attestations(b.endpoint, m, _attesterPks(1, 2));
        vm.expectEmit(true, true, true, false, address(b.endpoint));
        emit BridgeEndpoint.MessageProcessed(expectedId, m.nonce, alice, AMOUNT, new address[](0));
        bytes32 id = b.endpoint.receiveMessage(m, sigs);
        assertEq(id, expectedId, "same id on both chains");
        assertEq(b.token.balanceOf(alice), AMOUNT);
        assertTrue(b.endpoint.processed(id));
        vm.chainId(CHAIN_A);
        _conserved();
    }

    function test_BRG_SC_02_BurnAndReleaseBack() public {
        _deliverB(_lock(alice, alice, AMOUNT), _attesterPks(1, 3));
        uint256 aliceA = token.balanceOf(alice);

        vm.chainId(CHAIN_B);
        vm.prank(alice);
        b.endpoint.send(alice, 4_000e6);
        assertEq(b.token.balanceOf(alice), 6_000e6, "burned on B");
        BridgeEndpoint.Message memory back = _msgBtoA(b.endpoint.outboundNonce(), alice, alice, 4_000e6);

        vm.chainId(CHAIN_A);
        endpointA.receiveMessage(back, _attestations(endpointA, back, _attesterPks(2, 3)));
        assertEq(token.balanceOf(alice), aliceA + 4_000e6, "released on A");
        _conserved();
    }

    function test_BRG_SC_03_ReplayRefused() public {
        BridgeEndpoint.Message memory m = _lock(alice, alice, AMOUNT);
        bytes32 id = _deliverB(m, _attesterPks(1, 2));
        bytes[] memory sigs = _attestations(b.endpoint, m, _attesterPks(1, 2));
        vm.expectRevert(abi.encodeWithSelector(BridgeEndpoint.BridgeEndpoint__AlreadyProcessed.selector, id));
        b.endpoint.receiveMessage(m, sigs);
        // A different attester pair does not make it a new message either.
        sigs = _attestations(b.endpoint, m, _attesterPks(2, 3));
        vm.expectRevert(abi.encodeWithSelector(BridgeEndpoint.BridgeEndpoint__AlreadyProcessed.selector, id));
        b.endpoint.receiveMessage(m, sigs);
        assertEq(b.token.balanceOf(alice), AMOUNT, "minted once");
    }

    function test_BRG_SC_04_ForgedMessageWithoutLockRefused() public {
        // A message nobody locked for, signed by one attester and by an outsider key.
        BridgeEndpoint.Message memory m = _msgAtoB(99, attacker, alice, AMOUNT);
        uint256[] memory pks = new uint256[](2);
        pks[0] = attester1Pk;
        pks[1] = outsiderPk;
        vm.chainId(CHAIN_B);
        bytes[] memory sigs = _attestations(b.endpoint, m, pks);
        vm.expectRevert(abi.encodeWithSelector(BridgeEndpoint.BridgeEndpoint__NotAttester.selector, outsider));
        b.endpoint.receiveMessage(m, sigs);
    }

    function test_BRG_SC_05_OneAttesterOrDuplicateSignatureIsNotAQuorum() public {
        BridgeEndpoint.Message memory m = _lock(alice, alice, AMOUNT);
        vm.chainId(CHAIN_B);
        uint256[] memory one = new uint256[](1);
        one[0] = attester1Pk;
        bytes[] memory sigs = _attestations(b.endpoint, m, one);
        vm.expectRevert(abi.encodeWithSelector(BridgeEndpoint.BridgeEndpoint__BelowThreshold.selector, 1, 2));
        b.endpoint.receiveMessage(m, sigs);

        bytes[] memory dup = new bytes[](2);
        dup[0] = sigs[0];
        dup[1] = sigs[0];
        address a1 = vm.addr(attester1Pk);
        vm.expectRevert(
            abi.encodeWithSelector(
                BridgeEndpoint.BridgeEndpoint__SignersNotStrictlyIncreasing.selector, a1, a1
            )
        );
        b.endpoint.receiveMessage(m, dup);
    }

    function test_BRG_SC_06_SignatureForAnotherDestinationIsUseless() public {
        // Attesters sign a delivery to endpoint A (chain A domain); it is replayed on endpoint B.
        BridgeEndpoint.Message memory m = _lock(alice, alice, AMOUNT);
        vm.chainId(CHAIN_A);
        bytes[] memory sigsForA = _attestations(endpointA, m, _attesterPks(1, 2));
        vm.chainId(CHAIN_B);
        vm.expectRevert(); // recovers to some non-attester address
        b.endpoint.receiveMessage(m, sigsForA);
    }

    function test_BRG_SC_07_WrongDestinationOrUnknownSourceRefused() public {
        BridgeEndpoint.Message memory m = _lock(alice, alice, AMOUNT);
        // Delivered back to chain A's own endpoint.
        vm.chainId(CHAIN_A);
        bytes[] memory sigs = _attestations(endpointA, m, _attesterPks(1, 2));
        vm.expectRevert(
            abi.encodeWithSelector(
                BridgeEndpoint.BridgeEndpoint__WrongDestination.selector, CHAIN_B, address(b.endpoint)
            )
        );
        endpointA.receiveMessage(m, sigs);

        // A message claiming to come from a different contract on chain A.
        BridgeEndpoint.Message memory fake = m;
        fake.srcEndpoint = attacker;
        vm.chainId(CHAIN_B);
        sigs = _attestations(b.endpoint, fake, _attesterPks(1, 2));
        vm.expectRevert(
            abi.encodeWithSelector(BridgeEndpoint.BridgeEndpoint__UnknownSource.selector, CHAIN_A, attacker)
        );
        b.endpoint.receiveMessage(fake, sigs);
    }

    function test_BRG_SC_08_AnyFieldChangeInvalidatesSignatures() public {
        BridgeEndpoint.Message memory m = _lock(alice, alice, AMOUNT);
        vm.chainId(CHAIN_B);
        bytes[] memory sigs = _attestations(b.endpoint, m, _attesterPks(1, 2));
        BridgeEndpoint.Message memory more = m;
        more.amount = AMOUNT * 10;
        vm.expectRevert();
        b.endpoint.receiveMessage(more, sigs);
        BridgeEndpoint.Message memory other = m;
        other.recipient = attacker;
        vm.expectRevert();
        b.endpoint.receiveMessage(other, sigs);
        assertEq(b.token.totalSupply(), 0);
    }

    function test_BRG_SC_09_MaxPerMessageBoundsBothDirections() public {
        _issue(alice, 2 * MAX_PER_MESSAGE);
        vm.startPrank(alice);
        token.approve(address(endpointA), MAX_PER_MESSAGE + 1);
        vm.expectRevert(
            abi.encodeWithSelector(
                BridgeEndpoint.BridgeEndpoint__AboveMaxPerMessage.selector,
                MAX_PER_MESSAGE + 1,
                MAX_PER_MESSAGE
            )
        );
        endpointA.send(alice, MAX_PER_MESSAGE + 1);
        vm.stopPrank();
        // Even a correctly signed oversized inbound message is refused.
        BridgeEndpoint.Message memory big = _msgAtoB(1, alice, alice, MAX_PER_MESSAGE + 1);
        vm.chainId(CHAIN_B);
        bytes[] memory sigs = _attestations(b.endpoint, big, _attesterPks(1, 2));
        vm.expectRevert(
            abi.encodeWithSelector(
                BridgeEndpoint.BridgeEndpoint__AboveMaxPerMessage.selector,
                MAX_PER_MESSAGE + 1,
                MAX_PER_MESSAGE
            )
        );
        b.endpoint.receiveMessage(big, sigs);
    }

    function test_BRG_SC_10_PauseStopsBothDirectionsOnlyGovernanceUnpauses() public {
        BridgeEndpoint.Message memory m = _lock(alice, alice, AMOUNT);
        vm.chainId(CHAIN_B);
        vm.prank(pauser);
        b.endpoint.pause();
        bytes[] memory sigs = _attestations(b.endpoint, m, _attesterPks(1, 2));
        vm.expectRevert(Pausable.EnforcedPause.selector);
        b.endpoint.receiveMessage(m, sigs);
        bytes32 admin = b.endpoint.DEFAULT_ADMIN_ROLE();
        vm.prank(pauser);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, pauser, admin)
        );
        b.endpoint.unpause();
        vm.prank(address(b.timelock));
        b.endpoint.unpause();
        b.endpoint.receiveMessage(m, sigs);
        assertEq(b.token.balanceOf(alice), AMOUNT, "delivered after unpause; nothing lost while paused");
    }

    function test_BRG_SC_11_PermissioningSurvivesTheBridge() public {
        // bob is verified on A but not allow-listed on B: the delivery fails and can be retried after onboarding.
        _issue(bob, AMOUNT);
        BridgeEndpoint.Message memory m = _lock(bob, bob, AMOUNT);
        vm.chainId(CHAIN_B);
        bytes[] memory sigs = _attestations(b.endpoint, m, _attesterPks(1, 2));
        vm.expectRevert(abi.encodeWithSelector(BridgedRWAToken.BridgedRWAToken__NotAllowed.selector, bob));
        b.endpoint.receiveMessage(m, sigs);
        assertFalse(b.endpoint.processed(endpointA.messageId(m)), "a failed delivery is not consumed");
        _allowOnB(bob);
        vm.chainId(CHAIN_B);
        b.endpoint.receiveMessage(m, sigs);
        assertEq(b.token.balanceOf(bob), AMOUNT);
        // On A, release goes through the RWAToken's compliance: an unverified recipient is refused.
        BridgeEndpoint.Message memory none = _msgBtoA(1, bob, attacker, 1e6);
        vm.chainId(CHAIN_A);
        sigs = _attestations(endpointA, none, _attesterPks(1, 2));
        vm.expectRevert(abi.encodeWithSelector(RWAToken.RWAToken__TransferNotCompliant.selector, uint8(1)));
        endpointA.receiveMessage(none, sigs);
    }

    function test_BRG_SC_12_OnlyBridgeMintsAndPeerIsFixed() public {
        vm.chainId(CHAIN_B);
        bytes32 role = b.token.BRIDGE_ROLE();
        vm.prank(attacker);
        vm.expectRevert(
            abi.encodeWithSelector(IAccessControl.AccessControlUnauthorizedAccount.selector, attacker, role)
        );
        b.token.mint(attacker, 1);
        vm.prank(address(b.timelock));
        vm.expectRevert(BridgeEndpoint.BridgeEndpoint__PeerAlreadySet.selector);
        b.endpoint.setPeer(attacker);
        vm.chainId(CHAIN_A);
        vm.prank(address(timelock));
        vm.expectRevert(BridgeEndpoint.BridgeEndpoint__PeerAlreadySet.selector);
        endpointA.setPeer(attacker);
    }

    function test_BRG_SC_13_DeployerHoldsNothingAndConfigValidated() public {
        vm.chainId(CHAIN_B);
        assertFalse(b.endpoint.hasRole(b.endpoint.DEFAULT_ADMIN_ROLE(), address(this)));
        assertFalse(b.token.hasRole(b.token.DEFAULT_ADMIN_ROLE(), address(this)));
        assertTrue(b.endpoint.hasRole(b.endpoint.DEFAULT_ADMIN_ROLE(), address(b.timelock)));
        vm.prank(address(b.timelock));
        vm.expectRevert(
            abi.encodeWithSelector(BridgeEndpoint.BridgeEndpoint__InvalidThreshold.selector, 1, 3)
        );
        b.endpoint.setThreshold(1);
        address[] memory atts = new address[](0);
        vm.expectRevert(abi.encodeWithSelector(BridgeEndpoint.BridgeEndpoint__InvalidPeerChain.selector, 1));
        new BridgeEndpoint(
            address(1), address(2), BridgeEndpoint.Mode.Burn, address(3), 1, address(0), atts, 2, 1
        );
    }

    function test_BRG_SC_14_MalleableSignatureRefused() public {
        BridgeEndpoint.Message memory m = _lock(alice, alice, AMOUNT);
        vm.chainId(CHAIN_B);
        bytes[] memory sigs = _attestations(b.endpoint, m, _attesterPks(1, 2));
        bytes32 r;
        bytes32 s;
        uint8 v;
        // Packed signature: r (32) | s (32) | v (1)
        bytes memory sig0 = sigs[0];
        assembly ("memory-safe") {
            r := mload(add(sig0, 32))
            s := mload(add(sig0, 64))
            v := byte(0, mload(add(sig0, 96)))
        }
        uint256 n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141;
        bytes32 highS = bytes32(n - uint256(s));
        sigs[0] = abi.encodePacked(r, highS, v == 27 ? uint8(28) : uint8(27));
        vm.expectRevert(
            abi.encodeWithSelector(
                BridgeEndpoint.BridgeEndpoint__InvalidSignature.selector,
                0,
                ECDSA.RecoverError.InvalidSignatureS,
                highS
            )
        );
        b.endpoint.receiveMessage(m, sigs);
    }

    function testFuzz_BRG_SC_F1_RoundTripsConserveSupply(uint256 out, uint256 back) public {
        out = bound(out, 1, 100_000e6);
        back = bound(back, 0, out);
        uint256 aliceStart = token.balanceOf(alice);
        _deliverB(_lock(alice, alice, out), _attesterPks(1, 2));
        if (back > 0) {
            vm.chainId(CHAIN_B);
            vm.prank(alice);
            b.endpoint.send(alice, back);
            BridgeEndpoint.Message memory m = _msgBtoA(b.endpoint.outboundNonce(), alice, alice, back);
            vm.chainId(CHAIN_A);
            endpointA.receiveMessage(m, _attestations(endpointA, m, _attesterPks(1, 3)));
        }
        vm.chainId(CHAIN_A);
        _conserved();
        assertEq(token.balanceOf(alice) + b.token.balanceOf(alice), aliceStart, "alice's total across chains");
    }
}

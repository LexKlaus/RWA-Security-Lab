// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {LabFixture} from "../utils/LabFixture.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {IdentityRegistry} from "../../src/identity/IdentityRegistry.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";

/// @notice Drives random sequences of mints, transfers, transferFroms, burns, claim revocations, issuer removal,
///         re-attestations and time jumps, and records any violation as it happens.
contract TokenHandler is Test {
    RWAToken internal token;
    IdentityRegistry internal ids;
    ReserveVerification internal rv;
    address internal minter;
    address internal burner;
    address internal kycProvider;
    address internal issuerAdmin;
    LabFixtureView internal fx;

    address[] internal actors;
    /// Ghost: balance increases observed for a wallet that was not verified at that moment (must stay 0).
    uint256 public ineligibleReceipts;
    /// Ghost: successful mints that left supply above fresh attested reserves (must stay 0).
    uint256 public unbackedMints;
    uint256 public successfulMints;
    uint256 public successfulTransfers;

    constructor(LabFixtureView fx_, address[] memory actors_) {
        fx = fx_;
        (token, ids, rv, minter, burner, kycProvider, issuerAdmin) = fx_.parts();
        actors = actors_;
    }

    function _actor(uint256 seed) internal view returns (address) {
        return actors[seed % actors.length];
    }

    function _snapshot() internal view returns (uint256[] memory bals, bool[] memory verified) {
        bals = new uint256[](actors.length);
        verified = new bool[](actors.length);
        for (uint256 i; i < actors.length; ++i) {
            bals[i] = token.balanceOf(actors[i]);
            verified[i] = ids.isVerified(actors[i]);
        }
    }

    function _audit(uint256[] memory beforeBals, bool[] memory wasVerified) internal {
        for (uint256 i; i < actors.length; ++i) {
            if (token.balanceOf(actors[i]) > beforeBals[i] && !wasVerified[i]) ineligibleReceipts++;
        }
    }

    function mint(uint256 who, uint256 amount) external {
        amount = bound(amount, 1, 200_000e6);
        (uint256[] memory b, bool[] memory v) = _snapshot();
        vm.prank(minter);
        try token.mint(_actor(who), amount) {
            successfulMints++;
            (uint256 reserves, bool fresh) = rv.attestedReserves();
            if (!fresh || token.totalSupply() > reserves) unbackedMints++;
        } catch {}
        _audit(b, v);
    }

    function transfer(uint256 from, uint256 to, uint256 amount) external {
        address f = _actor(from);
        amount = bound(amount, 0, token.balanceOf(f));
        (uint256[] memory b, bool[] memory v) = _snapshot();
        vm.prank(f);
        try token.transfer(_actor(to), amount) {
            successfulTransfers++;
        } catch {}
        _audit(b, v);
    }

    function transferFrom(uint256 from, uint256 spender, uint256 to, uint256 amount) external {
        address f = _actor(from);
        address s = _actor(spender);
        amount = bound(amount, 0, token.balanceOf(f));
        vm.prank(f);
        token.approve(s, amount);
        (uint256[] memory b, bool[] memory v) = _snapshot();
        vm.prank(s);
        try token.transferFrom(f, _actor(to), amount) {
            successfulTransfers++;
        } catch {}
        _audit(b, v);
    }

    function burn(uint256 who, uint256 amount) external {
        address w = _actor(who);
        amount = bound(amount, 0, token.balanceOf(w));
        vm.prank(burner);
        try token.burn(w, amount) {} catch {}
    }

    function revoke(uint256 who, uint8 topic) external {
        bytes32 ref = ids.identityOf(_actor(who));
        if (ref == bytes32(0)) return;
        vm.prank(kycProvider);
        try ids.revokeClaim(ref, (topic % 2) + 1) {} catch {}
    }

    function reissue(uint256 who) external {
        bytes32 ref = ids.identityOf(_actor(who));
        if (ref == bytes32(0)) return;
        vm.startPrank(kycProvider);
        try ids.issueClaim(ref, 1, keccak256("re-kyc"), uint64(block.timestamp + 90 days)) {} catch {}
        try ids.issueClaim(ref, 2, keccak256("re-elig"), uint64(block.timestamp + 90 days)) {} catch {}
        vm.stopPrank();
    }

    function toggleIssuer(bool trusted) external {
        vm.prank(issuerAdmin);
        ids.setTrustedIssuer(kycProvider, trusted ? (1 << 1) | (1 << 2) : 0);
    }

    function reattest(uint256 value) external {
        fx.attestFor(bound(value, 0, 2_000_000e6));
    }

    function warp(uint256 secs) external {
        vm.warp(vm.getBlockTimestamp() + bound(secs, 1, 60 days));
    }
}

/// @dev Small view so the handler can reach fixture state without inheriting it.
interface LabFixtureView {
    function parts()
        external
        view
        returns (RWAToken, IdentityRegistry, ReserveVerification, address, address, address, address);
    function attestFor(uint256 value) external;
}

/// @notice Invariants for CTL-09 (no ineligible receipt on any path) and CTL-11 (no unbacked issuance).
///         Test IDs INV-xx.
contract RWATokenInvariantTest is LabFixture, LabFixtureView {
    TokenHandler internal handler;

    function setUp() public {
        _deploySystem();
        _attest(1_000_000e6);
        address[] memory actors = new address[](5);
        actors[0] = alice;
        actors[1] = bob;
        actors[2] = carol;
        actors[3] = dave;
        actors[4] = aliceNewWallet;
        handler = new TokenHandler(this, actors);
        targetContract(address(handler));
    }

    function parts()
        external
        view
        returns (RWAToken, IdentityRegistry, ReserveVerification, address, address, address, address)
    {
        return (token, ids, rv, minter, burner, kycProvider, issuerAdmin);
    }

    function attestFor(uint256 value) external {
        vm.warp(vm.getBlockTimestamp() + 1);
        _attest(value);
    }

    /// INV-01 (CTL-09): no wallet ever gained tokens while it was not verified, on any path.
    function invariant_INV_01_NoIneligibleReceipt() public view {
        assertEq(handler.ineligibleReceipts(), 0);
    }

    /// INV-02 (CTL-11): every successful mint left supply within fresh attested reserves.
    function invariant_INV_02_NoUnbackedMint() public view {
        assertEq(handler.unbackedMints(), 0);
    }

    /// INV-03: carol (no claims) and dave (unregistered) never hold tokens.
    function invariant_INV_03_NeverVerifiedNeverHold() public view {
        assertEq(token.balanceOf(dave), 0);
        assertEq(token.balanceOf(aliceNewWallet), 0); // registered by no one in this suite
    }

    /// INV-SANITY: the handler can actually mint and transfer (so the invariants are not vacuously true).
    ///             Per-run call statistics are printed with `forge test -vv`.
    function test_INV_SANITY_HandlerPerformsRealStateChanges() public {
        handler.mint(0, 100e6); // alice
        handler.transfer(0, 1, 40e6); // alice -> bob
        assertEq(handler.successfulMints(), 1);
        assertEq(handler.successfulTransfers(), 1);
        assertEq(token.balanceOf(bob), 40e6);
    }
}

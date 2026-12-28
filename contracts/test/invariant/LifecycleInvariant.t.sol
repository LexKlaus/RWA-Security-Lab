// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {LifecycleFixture} from "../lifecycle/LifecycleFixture.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {NavOracle} from "../../src/oracle/NavOracle.sol";
import {LabCash} from "../../src/settlement/LabCash.sol";
import {RedemptionQueue} from "../../src/vault/RedemptionQueue.sol";
import {BridgeEndpoint} from "../../src/bridge/BridgeEndpoint.sol";
import {BridgedRWAToken} from "../../src/bridge/BridgedRWAToken.sol";

/// @notice Random sequences of redemption, NAV, time and bridge operations by investors, the settler, the oracle
///         operator and an attacker (who replays and forges). Ghost variables record what SHOULD be true.
contract LifecycleHandler is Test {
    uint256 internal constant CHAIN_A = 31337;
    uint256 internal constant CHAIN_B = 31338;

    RWAToken internal token;
    NavOracle internal oracle;
    LabCash internal cash;
    RedemptionQueue internal queue;
    BridgeEndpoint internal endA;
    BridgeEndpoint internal endB;
    BridgedRWAToken internal tokenB;
    address internal settler;
    address internal operator;
    address[] internal investors;
    uint256[3] internal attesterPks;

    uint64 public navRound;
    uint256 public ghostPaid; // cash paid by claims
    uint256 public ghostClaimedAssets; // sum of assets of requests in Claimed state, counted at claim time
    uint256 public ghostDoubleClaims; // successful second claims (must stay 0)
    uint256 public ghostInflight; // tokens sent on one chain, not yet delivered on the other
    uint256 public ghostDoubleDeliveries; // successful deliveries of an already-processed message (must stay 0)
    uint256 public calls;

    BridgeEndpoint.Message[] internal outboxAtoB;
    BridgeEndpoint.Message[] internal outboxBtoA;
    mapping(uint256 id => bool) internal claimedOnce;
    mapping(bytes32 id => bool) internal delivered;

    struct Wiring {
        RWAToken token;
        NavOracle oracle;
        LabCash cash;
        RedemptionQueue queue;
        BridgeEndpoint endA;
        BridgeEndpoint endB;
        BridgedRWAToken tokenB;
        address settler;
        address operator;
    }

    constructor(Wiring memory w, address[] memory inv, uint256[3] memory pks, uint64 round) {
        (token, oracle, cash, queue, endA, endB, tokenB) =
        (w.token, w.oracle, w.cash, w.queue, w.endA, w.endB, w.tokenB);
        (settler, operator, investors, attesterPks, navRound) = (w.settler, w.operator, inv, pks, round);
    }

    function _inv(uint256 seed) internal view returns (address) {
        return investors[seed % investors.length];
    }

    // ------------------------------------------------------------------ redemption

    function request(uint256 seed, uint256 shares) external {
        vm.chainId(CHAIN_A);
        address who = _inv(seed);
        uint256 bal = token.balanceOf(who);
        if (bal == 0) return;
        shares = bound(shares, 1, bal);
        vm.startPrank(who);
        token.approve(address(queue), shares);
        queue.requestRedeem(shares, who);
        vm.stopPrank();
        ++calls;
    }

    function approve(uint256 idSeed) external {
        vm.chainId(CHAIN_A);
        uint256 n = queue.requestCount();
        if (n == 0) return;
        vm.prank(settler);
        try queue.approve(idSeed % n + 1) {} catch {}
        ++calls;
    }

    function claim(uint256 idSeed) external {
        vm.chainId(CHAIN_A);
        uint256 n = queue.requestCount();
        if (n == 0) return;
        uint256 id = idSeed % n + 1;
        RedemptionQueue.Request memory r = queue.getRequest(id);
        vm.prank(r.receiver);
        try queue.claim(id) returns (uint256 paid) {
            if (claimedOnce[id]) ++ghostDoubleClaims;
            claimedOnce[id] = true;
            ghostPaid += paid;
            ghostClaimedAssets += r.assets;
        } catch {}
        ++calls;
    }

    function cancelOrReject(uint256 idSeed, bool byOwner) external {
        vm.chainId(CHAIN_A);
        uint256 n = queue.requestCount();
        if (n == 0) return;
        uint256 id = idSeed % n + 1;
        if (byOwner) {
            vm.prank(queue.getRequest(id).owner);
            try queue.cancel(id) {} catch {}
        } else {
            vm.prank(settler);
            try queue.reject(id) {} catch {}
        }
        ++calls;
    }

    function publishNav(uint256 price, uint8 decSeed) external {
        vm.chainId(CHAIN_A);
        uint8 dec = [uint8(6), 8, 18][decSeed % 3];
        price = bound(price, 1, 3 * 10 ** dec);
        vm.prank(operator);
        try oracle.publish(navRound + 1, price, dec, uint64(vm.getBlockTimestamp())) {
            ++navRound;
            // A tripping round does not consume the round number; nothing to track here.
            if (oracle.latestRound().roundId != navRound) --navRound;
        } catch {}
        ++calls;
    }

    function warp(uint256 secs) external {
        vm.warp(vm.getBlockTimestamp() + bound(secs, 1, 2 days));
    }

    // ------------------------------------------------------------------ bridge

    function _sigs(BridgeEndpoint dst, BridgeEndpoint.Message memory m)
        internal
        view
        returns (bytes[] memory s)
    {
        bytes32 d = dst.attestationDigest(m);
        uint256 p1 = attesterPks[0];
        uint256 p2 = attesterPks[1];
        if (vm.addr(p1) > vm.addr(p2)) (p1, p2) = (p2, p1);
        s = new bytes[](2);
        (uint8 v, bytes32 r, bytes32 ss) = vm.sign(p1, d);
        s[0] = abi.encodePacked(r, ss, v);
        (v, r, ss) = vm.sign(p2, d);
        s[1] = abi.encodePacked(r, ss, v);
    }

    function bridgeOut(uint256 seed, uint256 amount) external {
        vm.chainId(CHAIN_A);
        address who = _inv(seed);
        uint256 bal = token.balanceOf(who);
        if (bal == 0) return;
        amount = bound(amount, 1, bal < 1_000_000e6 ? bal : 1_000_000e6);
        vm.startPrank(who);
        token.approve(address(endA), amount);
        try endA.send(who, amount) {
            outboxAtoB.push(
                BridgeEndpoint.Message(
                    CHAIN_A, address(endA), CHAIN_B, address(endB), endA.outboundNonce(), who, who, amount
                )
            );
            ghostInflight += amount;
        } catch {}
        vm.stopPrank();
        ++calls;
    }

    function bridgeBack(uint256 seed, uint256 amount) external {
        vm.chainId(CHAIN_B);
        address who = _inv(seed);
        uint256 bal = tokenB.balanceOf(who);
        if (bal == 0) return;
        amount = bound(amount, 1, bal);
        vm.prank(who);
        try endB.send(who, amount) {
            outboxBtoA.push(
                BridgeEndpoint.Message(
                    CHAIN_B, address(endB), CHAIN_A, address(endA), endB.outboundNonce(), who, who, amount
                )
            );
            ghostInflight += amount;
        } catch {}
        vm.chainId(CHAIN_A);
        ++calls;
    }

    /// @dev Delivers (or re-delivers: the attacker's replay) a message from either outbox.
    function deliver(uint256 idx, bool toB) external {
        BridgeEndpoint.Message[] storage box = toB ? outboxAtoB : outboxBtoA;
        if (box.length == 0) return;
        BridgeEndpoint.Message memory m = box[idx % box.length];
        BridgeEndpoint dst = toB ? endB : endA;
        vm.chainId(toB ? CHAIN_B : CHAIN_A);
        bytes32 id = dst.messageId(m);
        try dst.receiveMessage(m, _sigs(dst, m)) {
            if (delivered[id]) ++ghostDoubleDeliveries;
            delivered[id] = true;
            ghostInflight -= m.amount;
        } catch {}
        vm.chainId(CHAIN_A);
        ++calls;
    }
}

/// @notice Module 07/08 invariants (CTL-16, CTL-18, CTL-19, CTL-20). Test IDs INV-07..INV-13.
contract LifecycleInvariantTest is LifecycleFixture {
    LifecycleHandler internal handler;

    function setUp() public {
        _deployLifecycle();
        address[] memory inv = new address[](2);
        inv[0] = alice;
        inv[1] = bob;
        _issue(alice, 2_000_000e6);
        _issue(bob, 2_000_000e6);
        _allowOnB(alice);
        _allowOnB(bob);
        _fundQueue(1_000_000e6);
        _publishNav(NAV_1);
        handler = new LifecycleHandler(
            LifecycleHandler.Wiring(
                token, oracle, cash, queue, endpointA, b.endpoint, b.token, settler, oracleOperator
            ),
            inv,
            [attester1Pk, attester2Pk, attester3Pk],
            navRound
        );
        targetContract(address(handler));
    }

    /// @dev INV-07: the queue can always pay what it promised.
    function invariant_INV_07_CashCoversReservedClaims() public view {
        assertGe(cash.balanceOf(address(queue)), queue.reservedAssets());
    }

    /// @dev INV-08: tokens held by the queue are exactly those of Pending requests.
    function invariant_INV_08_EscrowEqualsPendingShares() public view {
        assertEq(token.balanceOf(address(queue)), queue.pendingShares());
    }

    /// @dev INV-09: no request is paid twice, and payouts equal the approved amounts.
    function invariant_INV_09_EachRequestPaidAtMostOnce() public view {
        assertEq(handler.ghostDoubleClaims(), 0);
        assertEq(handler.ghostPaid(), handler.ghostClaimedAssets());
        assertEq(
            cash.balanceOf(address(queue)) + handler.ghostPaid(), 1_000_000e6, "cash only leaves via claims"
        );
    }

    /// @dev INV-10: whatever was published, the stored NAV is within bounds.
    function invariant_INV_10_StoredNavWithinBounds() public view {
        NavOracle.Round memory r = oracle.latestRound();
        assertGe(r.price18, oracle.minPrice18());
        assertLe(r.price18, oracle.maxPrice18());
    }

    /// @dev INV-11: supply conservation across chains: locked on A == supply on B + messages in flight.
    function invariant_INV_11_CrossChainSupplyConserved() public view {
        assertEq(endpointA.totalLocked(), b.token.totalSupply() + handler.ghostInflight());
        assertEq(token.balanceOf(address(endpointA)), endpointA.totalLocked());
    }

    /// @dev INV-12: replays never succeed.
    function invariant_INV_12_NoMessageDeliveredTwice() public view {
        assertEq(handler.ghostDoubleDeliveries(), 0);
    }

    /// @dev INV-13: every bridged unit on chain B is backed by a unit locked on chain A, so bridging can never
    ///      create claims on the bond beyond what was issued on A.
    function invariant_INV_13_BridgedUnitsBackedOneToOne() public view {
        assertLe(b.token.totalSupply(), endpointA.totalLocked());
    }

    function test_INV_SANITY_LifecycleHandlerDoesRealWork() public {
        handler.request(0, 1_000e6);
        handler.approve(0);
        handler.claim(0);
        handler.bridgeOut(1, 5_000e6);
        handler.deliver(0, true);
        handler.deliver(0, true); // replay attempt
        handler.bridgeBack(1, 2_000e6);
        handler.deliver(0, false);
        assertGt(handler.ghostPaid(), 0, "a claim was paid");
        assertEq(b.token.balanceOf(bob), 3_000e6, "bridged out and partly back");
        assertEq(handler.ghostInflight(), 0);
        assertEq(handler.ghostDoubleDeliveries(), 0);
    }
}

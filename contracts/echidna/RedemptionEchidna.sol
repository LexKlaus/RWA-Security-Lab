// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {NavOracle} from "../src/oracle/NavOracle.sol";
import {RedemptionQueue} from "../src/vault/RedemptionQueue.sol";
import {BridgeEndpoint} from "../src/bridge/BridgeEndpoint.sol";
import {EchidnaTargets as T} from "./generated/EchidnaTargets.sol";

interface IHevm {
    function prank(address) external;
    function warp(uint256) external;
}

/// @notice Echidna 2.4.0 properties for Modules 06-08 (CTL-18), run in FORK mode against the chain-A Anvil node
///         after infrastructure/scripts/phase4-e2e.sh has deployed and exercised the system
///         (infrastructure/scripts/echidna-check.sh). Fork mode is used because Echidna's EVM reports a fixed
///         chain id and has no chain-id cheatcode, so the lab contracts (LabNetworkGuard: 31337/31338 only)
///         cannot be deployed inside Echidna itself; here they are the real deployed contracts.
///         Echidna calls the action functions below in random order with random arguments, acting as the
///         investors, the settler, the oracle operator and governance (hevm.prank), and checks the echidna_* properties after
///         every call. Test IDs ECH-01..07.
contract RedemptionEchidna {
    IHevm internal constant HEVM = IHevm(0x7109709ECfa91a80626fF3989D68f67F5b1DD12D);
    IERC20 internal constant TOKEN = IERC20(T.TOKEN);
    IERC20 internal constant CASH = IERC20(T.CASH);
    NavOracle internal constant ORACLE = NavOracle(T.ORACLE);
    RedemptionQueue internal constant QUEUE = RedemptionQueue(T.QUEUE);
    BridgeEndpoint internal constant ENDPOINT = BridgeEndpoint(T.ENDPOINT_A);

    uint256 internal immutable cashAtStart;
    uint256 public ghostPaid;
    uint256 public ghostDoubleClaims;
    uint256 public ghostApprovedWithoutPrice;
    uint256 public ghostMispriced;
    mapping(uint256 => bool) internal claimed;

    constructor() {
        cashAtStart = CASH.balanceOf(T.QUEUE);
        // Echidna starts its own clock; move it to just after the forked chain's latest NAV so that publishing,
        // staleness and the daily cap behave as on the node.
        uint256 t = uint256(ORACLE.latestRound().asOf) + 60;
        if (block.timestamp < t) HEVM.warp(t);
    }

    function _investor(uint256 seed) internal pure returns (address) {
        return seed % 2 == 0 ? T.ALICE : T.BOB;
    }

    // ---------------------------------------------------------------- actions

    function request(uint256 seed, uint256 shares) public {
        address who = _investor(seed);
        uint256 bal = TOKEN.balanceOf(who);
        if (bal == 0) return;
        shares = 1 + (shares % bal);
        HEVM.prank(who);
        TOKEN.approve(T.QUEUE, shares);
        HEVM.prank(who);
        QUEUE.requestRedeem(shares, who);
    }

    function approve(uint256 idSeed) public {
        uint256 n = QUEUE.requestCount();
        if (n == 0) return;
        uint256 id = 1 + (idSeed % n);
        (bool priceOk, uint256 price18,,) = ORACLE.tryPrice();
        HEVM.prank(T.SETTLER);
        try QUEUE.approve(id) returns (uint256 assets) {
            if (!priceOk) ++ghostApprovedWithoutPrice;
            RedemptionQueue.Request memory r = QUEUE.getRequest(id);
            if (r.price18 != price18 || assets != r.shares * price18 / 1e18) ++ghostMispriced;
        } catch {}
    }

    function claim(uint256 idSeed) public {
        uint256 n = QUEUE.requestCount();
        if (n == 0) return;
        uint256 id = 1 + (idSeed % n);
        RedemptionQueue.Request memory r = QUEUE.getRequest(id);
        HEVM.prank(r.receiver);
        try QUEUE.claim(id) returns (uint256 paid) {
            if (claimed[id]) ++ghostDoubleClaims;
            claimed[id] = true;
            ghostPaid += paid;
        } catch {}
    }

    function cancel(uint256 idSeed) public {
        uint256 n = QUEUE.requestCount();
        if (n == 0) return;
        uint256 id = 1 + (idSeed % n);
        HEVM.prank(QUEUE.getRequest(id).owner);
        try QUEUE.cancel(id) {} catch {}
    }

    function reject(uint256 idSeed) public {
        uint256 n = QUEUE.requestCount();
        if (n == 0) return;
        HEVM.prank(T.SETTLER);
        try QUEUE.reject(1 + (idSeed % n)) {} catch {}
    }

    /// @dev Any value, any decimals, any age: mostly refused or trips the breaker.
    function publishRaw(uint256 price, uint8 decSeed, uint32 age) public {
        uint8 dec = decSeed % 19;
        price = price % (3 * 10 ** dec + 1);
        _publish(price, dec, uint64(block.timestamp - (age % 2 days)));
    }

    /// @dev A plausible update: within +/-10 % of the last NAV, 18 decimals, fresh.
    function publishNear(uint16 moveSeed) public {
        uint256 last = ORACLE.latestRound().price18;
        uint256 bps = 9000 + (uint256(moveSeed) % 2001);
        _publish(last * bps / 10_000, 18, uint64(block.timestamp));
    }

    function _publish(uint256 price, uint8 dec, uint64 asOf) internal {
        uint64 next = ORACLE.latestRound().roundId + 1;
        HEVM.prank(T.ORACLE_OPERATOR);
        try ORACLE.publish(next, price, dec, asOf) {} catch {}
    }

    /// @dev Governance (the timelock) confirms a NAV and resets a tripped breaker.
    function governanceReset(uint256 price) public {
        if (!ORACLE.breakerTripped()) return;
        price = ORACLE.minPrice18() + (price % (ORACLE.maxPrice18() - ORACLE.minPrice18() + 1));
        HEVM.prank(T.TIMELOCK);
        try ORACLE.resetCircuitBreaker(price, uint64(block.timestamp)) {} catch {}
    }

    function passTime(uint32 secs) public {
        HEVM.warp(block.timestamp + (secs % 3 days));
    }

    // ---------------------------------------------------------------- properties

    /// ECH-01: the queue always holds the cash it has promised to claimants.
    function echidna_ECH_01_cash_covers_reserved() public view returns (bool) {
        return CASH.balanceOf(T.QUEUE) >= QUEUE.reservedAssets();
    }

    /// ECH-02: escrowed tokens are exactly the shares of Pending requests.
    function echidna_ECH_02_escrow_equals_pending() public view returns (bool) {
        return TOKEN.balanceOf(T.QUEUE) == QUEUE.pendingShares();
    }

    /// ECH-03: no request is claimed twice (AC-06), and cash leaves the queue only through claims.
    function echidna_ECH_03_paid_at_most_once() public view returns (bool) {
        return ghostDoubleClaims == 0 && CASH.balanceOf(T.QUEUE) + ghostPaid == cashAtStart;
    }

    /// ECH-04: nothing is approved without a usable NAV (stale, missing or breaker tripped -> no approval; AC-05).
    function echidna_ECH_04_no_approval_without_price() public view returns (bool) {
        return ghostApprovedWithoutPrice == 0;
    }

    /// ECH-05: approved payouts use exactly the oracle NAV, rounded down (6-decimal token and cash).
    function echidna_ECH_05_payout_priced_at_nav() public view returns (bool) {
        return ghostMispriced == 0;
    }

    /// ECH-06: whatever the operator publishes, the stored NAV stays within the governed bounds.
    function echidna_ECH_06_stored_nav_within_bounds() public view returns (bool) {
        uint256 p = ORACLE.latestRound().price18;
        return p >= ORACLE.minPrice18() && p <= ORACLE.maxPrice18();
    }

    /// ECH-07: the bridge escrow on chain A holds exactly what it reports as locked.
    /// Static guard on the deployed state: the harness has no bridge actions (bridge delivery checks block.chainid,
    /// which Echidna cannot set), so conservation under change is tested by Foundry INV-11..13 and E2E-P4-08..11.
    function echidna_ECH_07_bridge_escrow_matches_locked() public view returns (bool) {
        return TOKEN.balanceOf(T.ENDPOINT_A) == ENDPOINT.totalLocked();
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {SeparationOfDuties} from "../governance/SeparationOfDuties.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";
import {Decimals} from "./Decimals.sol";

/// @title NavOracle
/// @notice Net asset value (NAV) per token unit for the SIMULATED bond programme, published by an oracle operator
///         and checked before anything may use it (Module 06).
/// @dev    Controls:
///         * CTL-14 every update is checked for sequence, timestamp (not future, not older than `maxAge`, newer
///           than the last), decimals (<= 18, normalised to 18) and absolute bounds; a jump larger than
///           `maxDeviationBps` against the last accepted NAV trips a circuit breaker instead of being accepted.
///         * CTL-15 consumers call `tryPrice`, which answers "not usable" with a reason when the NAV is stale,
///           the breaker is tripped or no NAV exists. They must then stay in their documented safe state (the
///           redemption queue keeps requests Pending). Only governance (DEFAULT_ADMIN = timelock) can reset the
///           breaker, and it must set a confirmed NAV when doing so (manual fallback).
///         * CTL-02 the operator who publishes can never be the administrator who sets the bounds.
///         The breaker does not revert the tripping update: the update is recorded as rejected in an event, so
///         monitoring sees what was attempted. Out-of-bounds and malformed updates revert.
///         Educational code: not audited, holds no real value. All NAV figures are fictional.
contract NavOracle is SeparationOfDuties, LabNetworkGuard {
    bytes32 public constant ORACLE_OPERATOR_ROLE = keccak256("ORACLE_OPERATOR_ROLE");

    uint16 public constant BPS = 10_000;
    uint16 public constant MAX_DEVIATION_LIMIT_BPS = 5_000;
    uint64 public constant MIN_STALENESS = 1 hours;
    uint64 public constant MAX_STALENESS = 7 days;

    /// @notice Why a NAV is not usable right now (0 = usable).
    uint8 public constant OK = 0;
    uint8 public constant NO_PRICE = 1;
    uint8 public constant STALE = 2;
    uint8 public constant BREAKER_TRIPPED = 3;

    struct Round {
        uint64 roundId;
        uint64 asOf;
        uint256 price18;
    }

    Round private _latest;
    bool public breakerTripped;

    uint256 public minPrice18;
    uint256 public maxPrice18;
    uint16 public maxDeviationBps;
    /// @notice A NAV older than this (by its own asOf) is stale for consumers and refused as an update.
    uint64 public maxStaleness;

    event NavAccepted(uint64 indexed roundId, uint256 price18, uint64 asOf, address indexed by);
    event CircuitBreakerTripped(
        uint64 indexed roundId,
        uint256 rejectedPrice18,
        uint256 lastPrice18,
        uint256 deviationBps,
        address indexed by
    );
    event CircuitBreakerReset(uint256 confirmedPrice18, uint64 asOf, address indexed by);
    event BoundsChanged(uint256 minPrice18, uint256 maxPrice18, uint16 maxDeviationBps, uint64 maxStaleness);

    error NavOracle__ZeroAddress();
    error NavOracle__BreakerTripped();
    error NavOracle__UnexpectedRound(uint64 expected, uint64 provided);
    error NavOracle__NotNewer(uint64 latestAsOf, uint64 providedAsOf);
    error NavOracle__FutureDated(uint64 asOf, uint256 nowTs);
    error NavOracle__TooOld(uint64 asOf, uint256 nowTs, uint64 maxStaleness);
    error NavOracle__UnsupportedDecimals(uint8 decimals);
    error NavOracle__OutOfBounds(uint256 price18, uint256 minPrice18, uint256 maxPrice18);
    error NavOracle__InvalidConfig();
    error NavOracle__NoUsablePrice(uint8 reason);

    constructor(
        address admin,
        address operator,
        uint256 minPrice18_,
        uint256 maxPrice18_,
        uint16 maxDeviationBps_,
        uint64 maxStaleness_
    ) {
        if (admin == address(0) || operator == address(0)) {
            revert NavOracle__ZeroAddress();
        }
        _setConfig(minPrice18_, maxPrice18_, maxDeviationBps_, maxStaleness_);
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(ORACLE_OPERATOR_ROLE, operator);
    }

    // ------------------------------------------------------------------ publishing (oracle operator)

    /// @notice Publish a NAV. `price` is in `priceDecimals` (e.g. 8 for a feed-style value); it is normalised to
    ///         18 decimals before any check. Returns true if accepted, false if it tripped the circuit breaker.
    function publish(uint64 roundId, uint256 price, uint8 priceDecimals, uint64 asOf)
        external
        onlyRole(ORACLE_OPERATOR_ROLE)
        returns (bool accepted)
    {
        if (breakerTripped) revert NavOracle__BreakerTripped();
        Round memory last = _latest;
        if (roundId != last.roundId + 1) revert NavOracle__UnexpectedRound(last.roundId + 1, roundId);
        if (asOf > block.timestamp) revert NavOracle__FutureDated(asOf, block.timestamp);
        if (asOf <= last.asOf) revert NavOracle__NotNewer(last.asOf, asOf);
        if (block.timestamp - asOf > maxStaleness) {
            revert NavOracle__TooOld(asOf, block.timestamp, maxStaleness);
        }
        if (priceDecimals > Decimals.PRICE_DECIMALS) revert NavOracle__UnsupportedDecimals(priceDecimals);
        uint256 p = Decimals.rescale(price, priceDecimals, Decimals.PRICE_DECIMALS, false);
        if (p < minPrice18 || p > maxPrice18) revert NavOracle__OutOfBounds(p, minPrice18, maxPrice18);

        if (last.roundId != 0) {
            uint256 dev = deviationBps(last.price18, p);
            if (dev > maxDeviationBps) {
                breakerTripped = true;
                emit CircuitBreakerTripped(roundId, p, last.price18, dev, msg.sender);
                return false;
            }
        }
        _latest = Round(roundId, asOf, p);
        emit NavAccepted(roundId, p, asOf, msg.sender);
        return true;
    }

    // ------------------------------------------------------------------ consumers

    /// @notice Is there a NAV that may be used for settlement now? Never reverts.
    function tryPrice() public view returns (bool ok, uint256 price18, uint64 asOf, uint8 reason) {
        Round memory r = _latest;
        if (r.roundId == 0) return (false, 0, 0, NO_PRICE);
        if (breakerTripped) return (false, 0, r.asOf, BREAKER_TRIPPED);
        if (block.timestamp - r.asOf > maxStaleness) return (false, 0, r.asOf, STALE);
        return (true, r.price18, r.asOf, OK);
    }

    /// @notice Like `tryPrice` but reverts with the reason; for callers that must not continue without a NAV.
    function requirePrice() external view returns (uint256 price18, uint64 asOf) {
        (bool ok, uint256 p, uint64 a, uint8 reason) = tryPrice();
        if (!ok) revert NavOracle__NoUsablePrice(reason);
        return (p, a);
    }

    function latestRound() external view returns (Round memory) {
        return _latest;
    }

    /// @notice |new - old| / old in basis points, rounded up (a borderline jump counts against the update).
    function deviationBps(uint256 oldPrice, uint256 newPrice) public pure returns (uint256) {
        uint256 diff = newPrice > oldPrice ? newPrice - oldPrice : oldPrice - newPrice;
        return (diff * BPS + oldPrice - 1) / oldPrice;
    }

    // ------------------------------------------------------------------ governance (timelock)

    /// @notice Governance fallback: set a confirmed NAV (e.g. from the fund administrator's official valuation)
    ///         and re-enable publishing. The confirmed NAV must itself be within bounds and not stale.
    function resetCircuitBreaker(uint256 confirmedPrice18, uint64 asOf)
        external
        onlyRole(DEFAULT_ADMIN_ROLE)
    {
        if (confirmedPrice18 < minPrice18 || confirmedPrice18 > maxPrice18) {
            revert NavOracle__OutOfBounds(confirmedPrice18, minPrice18, maxPrice18);
        }
        if (asOf > block.timestamp) revert NavOracle__FutureDated(asOf, block.timestamp);
        if (asOf < _latest.asOf) revert NavOracle__NotNewer(_latest.asOf, asOf);
        if (block.timestamp - asOf > maxStaleness) {
            revert NavOracle__TooOld(asOf, block.timestamp, maxStaleness);
        }
        breakerTripped = false;
        _latest = Round(_latest.roundId, asOf, confirmedPrice18);
        emit CircuitBreakerReset(confirmedPrice18, asOf, msg.sender);
    }

    function setConfig(
        uint256 minPrice18_,
        uint256 maxPrice18_,
        uint16 maxDeviationBps_,
        uint64 maxStaleness_
    ) external onlyRole(DEFAULT_ADMIN_ROLE) {
        _setConfig(minPrice18_, maxPrice18_, maxDeviationBps_, maxStaleness_);
    }

    function _setConfig(uint256 minP, uint256 maxP, uint16 dev, uint64 staleness) private {
        if (minP == 0 || minP >= maxP || dev == 0 || dev > MAX_DEVIATION_LIMIT_BPS) {
            revert NavOracle__InvalidConfig();
        }
        if (staleness < MIN_STALENESS || staleness > MAX_STALENESS) revert NavOracle__InvalidConfig();
        minPrice18 = minP;
        maxPrice18 = maxP;
        maxDeviationBps = dev;
        maxStaleness = staleness;
        emit BoundsChanged(minP, maxP, dev, staleness);
    }

    function _conflictingRolePairs() internal pure override returns (bytes32[2][] memory p) {
        p = new bytes32[2][](1);
        p[0] = [DEFAULT_ADMIN_ROLE, ORACLE_OPERATOR_ROLE];
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {SeparationOfDuties} from "../governance/SeparationOfDuties.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";
import {RWAToken} from "../token/RWAToken.sol";
import {NavOracle} from "../oracle/NavOracle.sol";
import {Decimals} from "../oracle/Decimals.sol";

/// @title RedemptionQueue
/// @notice Asynchronous redemption of the SIMULATED bond token into simulated cash, modelled on the request /
///         claim pattern of ERC-7540 (Module 07). This is a concept demonstration, not an ERC-7540 implementation.
/// @dev    Lifecycle (every transition emits an event, CTL-16 / SR-17):
///           requestRedeem: Pending   - the investor's tokens are escrowed here; a unique id is returned
///           approve:       Claimable - NAV must be usable (CTL-15), cash must be available and within the daily
///                                      cap (CTL-17); the payout is fixed and reserved, escrowed tokens burned
///           claim:         Claimed   - the reserved cash is paid exactly once to the request's receiver
///           cancel/reject: Cancelled / Rejected - escrowed tokens go back to the owner
///         Safe state: if the NAV is stale, missing or the oracle's circuit breaker is tripped, `approve` reverts
///         with the reason and the request simply stays Pending; nothing is priced with a bad NAV.
///         The settler cannot choose the price or the amount: both come from the request and the oracle.
///         Invariants (CTL-18, tested by forge invariants and Echidna): cash held >= cash reserved for claims;
///         tokens held == tokens of Pending requests; a request is paid at most once.
///         The queue needs BURNER_ROLE on the token and a verified identity of its own (it receives tokens).
///         Educational code: not audited, holds no real value.
contract RedemptionQueue is SeparationOfDuties, ReentrancyGuard, LabNetworkGuard {
    using SafeERC20 for IERC20;

    bytes32 public constant SETTLER_ROLE = keccak256("SETTLER_ROLE");

    enum Status {
        None,
        Pending,
        Claimable,
        Claimed,
        Cancelled,
        Rejected
    }

    struct Request {
        address owner;
        address receiver;
        uint256 shares;
        uint256 assets;
        uint256 price18;
        uint64 requestedAt;
        uint64 navAsOf;
        Status status;
    }

    RWAToken public immutable token;
    IERC20 public immutable cash;
    NavOracle public immutable oracle;
    uint8 public immutable tokenDecimals;
    uint8 public immutable cashDecimals;

    mapping(uint256 id => Request) private _requests;
    uint256 public requestCount;
    /// @notice Cash already promised to Claimable requests; not available for new approvals.
    uint256 public reservedAssets;
    /// @notice Tokens escrowed by Pending requests.
    uint256 public pendingShares;

    /// @notice Maximum cash that may be committed by approvals per UTC day (CTL-17).
    uint256 public dailyCap;
    uint256 public approvedToday;
    uint64 public currentDay;

    event RedeemRequested(
        uint256 indexed id, address indexed owner, address indexed receiver, uint256 shares
    );
    event RedeemApproved(
        uint256 indexed id, uint256 assets, uint256 price18, uint64 navAsOf, address indexed by
    );
    event RedeemClaimed(uint256 indexed id, address indexed receiver, uint256 assets);
    event RedeemCancelled(uint256 indexed id, address indexed owner);
    event RedeemRejected(uint256 indexed id, address indexed by);
    event DailyCapChanged(uint256 previousCap, uint256 newCap);

    error RedemptionQueue__ZeroAddress();
    error RedemptionQueue__ZeroAmount();
    error RedemptionQueue__UnknownRequest(uint256 id);
    error RedemptionQueue__WrongStatus(uint256 id, Status status);
    error RedemptionQueue__NotOwner(uint256 id, address caller);
    error RedemptionQueue__NotReceiver(uint256 id, address caller);
    error RedemptionQueue__NavUnavailable(uint8 reason);
    error RedemptionQueue__InsufficientLiquidity(uint256 needed, uint256 available);
    error RedemptionQueue__DailyCapExceeded(uint256 needed, uint256 remaining);
    error RedemptionQueue__NothingToPay(uint256 id);

    constructor(
        address admin,
        address settler,
        RWAToken token_,
        IERC20 cash_,
        uint8 cashDecimals_,
        NavOracle oracle_,
        uint256 dailyCap_
    ) {
        if (
            admin == address(0) || settler == address(0) || address(token_) == address(0)
                || address(cash_) == address(0) || address(oracle_) == address(0)
        ) revert RedemptionQueue__ZeroAddress();
        token = token_;
        cash = cash_;
        oracle = oracle_;
        tokenDecimals = token_.decimals();
        cashDecimals = cashDecimals_;
        dailyCap = dailyCap_;
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(SETTLER_ROLE, settler);
    }

    // ------------------------------------------------------------------ investor

    /// @notice Escrow `shares` tokens and open a redemption request paying `receiver`. Needs a token allowance.
    function requestRedeem(uint256 shares, address receiver) external nonReentrant returns (uint256 id) {
        if (shares == 0) revert RedemptionQueue__ZeroAmount();
        if (receiver == address(0)) revert RedemptionQueue__ZeroAddress();
        id = ++requestCount;
        _requests[id] = Request({
            owner: msg.sender,
            receiver: receiver,
            shares: shares,
            assets: 0,
            price18: 0,
            // forge-lint: disable-next-line(unsafe-typecast)
            requestedAt: uint64(block.timestamp),
            navAsOf: 0,
            status: Status.Pending
        });
        pendingShares += shares;
        emit RedeemRequested(id, msg.sender, receiver, shares);
        IERC20(address(token)).safeTransferFrom(msg.sender, address(this), shares);
    }

    /// @notice The owner withdraws a request that has not been approved yet.
    function cancel(uint256 id) external nonReentrant {
        Request storage r = _pending(id);
        if (r.owner != msg.sender) revert RedemptionQueue__NotOwner(id, msg.sender);
        r.status = Status.Cancelled;
        pendingShares -= r.shares;
        emit RedeemCancelled(id, msg.sender);
        IERC20(address(token)).safeTransfer(r.owner, r.shares);
    }

    /// @notice Pay a Claimable request. Only its receiver can claim; it can be claimed once.
    function claim(uint256 id) external nonReentrant returns (uint256 assets) {
        Request storage r = _requests[id];
        if (r.status == Status.None) revert RedemptionQueue__UnknownRequest(id);
        if (r.status != Status.Claimable) revert RedemptionQueue__WrongStatus(id, r.status);
        if (r.receiver != msg.sender) revert RedemptionQueue__NotReceiver(id, msg.sender);
        assets = r.assets;
        r.status = Status.Claimed;
        reservedAssets -= assets;
        emit RedeemClaimed(id, msg.sender, assets);
        cash.safeTransfer(msg.sender, assets);
    }

    // ------------------------------------------------------------------ settler

    /// @notice Price a Pending request at the current NAV and reserve its cash. Reverts (request stays Pending)
    ///         when the NAV is unusable, cash is short or the daily cap would be exceeded.
    function approve(uint256 id) external nonReentrant onlyRole(SETTLER_ROLE) returns (uint256 assets) {
        Request storage r = _pending(id);
        (bool ok, uint256 price18, uint64 asOf, uint8 reason) = oracle.tryPrice();
        if (!ok) revert RedemptionQueue__NavUnavailable(reason);
        // Payout rounds DOWN: the queue never pays more than the shares are worth.
        assets = Decimals.valueAt(r.shares, tokenDecimals, price18, cashDecimals, false);
        if (assets == 0) revert RedemptionQueue__NothingToPay(id);

        uint256 available = availableLiquidity();
        if (assets > available) revert RedemptionQueue__InsufficientLiquidity(assets, available);
        // forge-lint: disable-next-line(unsafe-typecast)
        uint64 day = uint64(block.timestamp / 1 days);
        if (day != currentDay) {
            currentDay = day;
            approvedToday = 0;
        }
        uint256 remaining = dailyCap > approvedToday ? dailyCap - approvedToday : 0;
        if (assets > remaining) revert RedemptionQueue__DailyCapExceeded(assets, remaining);

        approvedToday += assets;
        reservedAssets += assets;
        pendingShares -= r.shares;
        r.assets = assets;
        r.price18 = price18;
        r.navAsOf = asOf;
        r.status = Status.Claimable;
        emit RedeemApproved(id, assets, price18, asOf, msg.sender);
        token.burn(address(this), r.shares);
    }

    /// @notice Refuse a Pending request (e.g. sanctions hit); the escrowed tokens go back to the owner.
    function reject(uint256 id) external nonReentrant onlyRole(SETTLER_ROLE) {
        Request storage r = _pending(id);
        r.status = Status.Rejected;
        pendingShares -= r.shares;
        emit RedeemRejected(id, msg.sender);
        IERC20(address(token)).safeTransfer(r.owner, r.shares);
    }

    // ------------------------------------------------------------------ governance

    function setDailyCap(uint256 newCap) external onlyRole(DEFAULT_ADMIN_ROLE) {
        emit DailyCapChanged(dailyCap, newCap);
        dailyCap = newCap;
    }

    // ------------------------------------------------------------------ views

    /// @notice Cash that may be committed to new approvals.
    function availableLiquidity() public view returns (uint256) {
        uint256 bal = cash.balanceOf(address(this));
        return bal > reservedAssets ? bal - reservedAssets : 0;
    }

    function getRequest(uint256 id) external view returns (Request memory) {
        return _requests[id];
    }

    function _pending(uint256 id) private view returns (Request storage r) {
        r = _requests[id];
        if (r.status == Status.None) revert RedemptionQueue__UnknownRequest(id);
        if (r.status != Status.Pending) revert RedemptionQueue__WrongStatus(id, r.status);
    }

    function _conflictingRolePairs() internal pure override returns (bytes32[2][] memory p) {
        p = new bytes32[2][](1);
        p[0] = [DEFAULT_ADMIN_ROLE, SETTLER_ROLE];
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @title HashTimeLockEscrow
/// @notice Hash-time-locked escrow used for delivery-versus-payment across the two lab chains (Module 08,
///         control CTL-39). Deployed once per chain; holds no admin and no privileged role.
/// @dev    Cross-chain DvP with two escrows:
///           1. the seller locks the bond token on chain A for the buyer, hashlock H = keccak256(secret), timeout T_A;
///           2. the buyer locks cash on chain B for the seller, same H, timeout T_B < T_A (with a safety margin);
///           3. the seller claims the cash on B, which reveals `secret` on chain B;
///           4. the buyer (or anyone) uses `secret` to release the bond token to the buyer on A.
///         If any step does not happen before its timeout, each party refunds its own leg, so neither leg stays
///         final on its own. The remaining risk is timing: if the buyer misses T_A after the seller claimed, the
///         seller has both legs. The off-chain DvP coordinator therefore refuses plans whose margin is too small
///         (backend/app/services/dvp.py). Funds always go to the recipient or back to the sender, never to the
///         caller, so anyone can relay the secret.
///         Educational code: not audited, holds no real value.
contract HashTimeLockEscrow is ReentrancyGuard, LabNetworkGuard {
    using SafeERC20 for IERC20;

    uint64 public constant MIN_TIMELOCK = 1 hours;
    uint64 public constant MAX_TIMELOCK = 7 days;

    enum State {
        None,
        Locked,
        Claimed,
        Refunded
    }

    struct Lock {
        address sender;
        address recipient;
        address token;
        uint256 amount;
        bytes32 hashlock;
        uint64 timeout;
        State state;
    }

    mapping(bytes32 id => Lock) private _locks;
    uint256 public lockCount;

    event Locked(
        bytes32 indexed id,
        address indexed sender,
        address indexed recipient,
        address token,
        uint256 amount,
        bytes32 hashlock,
        uint64 timeout
    );
    event Claimed(bytes32 indexed id, bytes32 secret);
    event Refunded(bytes32 indexed id);

    error HashTimeLockEscrow__ZeroAddress();
    error HashTimeLockEscrow__ZeroAmount();
    error HashTimeLockEscrow__BadTimeout(uint64 timeout);
    error HashTimeLockEscrow__UnknownLock(bytes32 id);
    error HashTimeLockEscrow__NotLocked(bytes32 id, State state);
    error HashTimeLockEscrow__WrongSecret(bytes32 id);
    error HashTimeLockEscrow__Expired(bytes32 id, uint64 timeout);
    error HashTimeLockEscrow__NotExpired(bytes32 id, uint64 timeout);

    function lock(address token, uint256 amount, address recipient, bytes32 hashlock, uint64 timeout)
        external
        nonReentrant
        returns (bytes32 id)
    {
        if (token == address(0) || recipient == address(0)) revert HashTimeLockEscrow__ZeroAddress();
        if (amount == 0) revert HashTimeLockEscrow__ZeroAmount();
        if (timeout < block.timestamp + MIN_TIMELOCK || timeout > block.timestamp + MAX_TIMELOCK) {
            revert HashTimeLockEscrow__BadTimeout(timeout);
        }
        uint256 n = ++lockCount;
        id = keccak256(
            abi.encode(
                block.chainid, address(this), n, msg.sender, recipient, token, amount, hashlock, timeout
            )
        );
        _locks[id] = Lock(msg.sender, recipient, token, amount, hashlock, timeout, State.Locked);
        emit Locked(id, msg.sender, recipient, token, amount, hashlock, timeout);
        IERC20(token).safeTransferFrom(msg.sender, address(this), amount);
    }

    /// @notice Release to the recipient with the secret, before the timeout. Anyone may call.
    function claim(bytes32 id, bytes32 secret) external nonReentrant {
        Lock storage l = _locked(id);
        if (block.timestamp >= l.timeout) revert HashTimeLockEscrow__Expired(id, l.timeout);
        if (keccak256(abi.encodePacked(secret)) != l.hashlock) revert HashTimeLockEscrow__WrongSecret(id);
        l.state = State.Claimed;
        emit Claimed(id, secret);
        IERC20(l.token).safeTransfer(l.recipient, l.amount);
    }

    /// @notice Return the funds to the sender once the timeout has passed. Anyone may call.
    function refund(bytes32 id) external nonReentrant {
        Lock storage l = _locked(id);
        if (block.timestamp < l.timeout) revert HashTimeLockEscrow__NotExpired(id, l.timeout);
        l.state = State.Refunded;
        emit Refunded(id);
        IERC20(l.token).safeTransfer(l.sender, l.amount);
    }

    function getLock(bytes32 id) external view returns (Lock memory) {
        return _locks[id];
    }

    function _locked(bytes32 id) private view returns (Lock storage l) {
        l = _locks[id];
        if (l.state == State.None) revert HashTimeLockEscrow__UnknownLock(id);
        if (l.state != State.Locked) revert HashTimeLockEscrow__NotLocked(id, l.state);
    }
}

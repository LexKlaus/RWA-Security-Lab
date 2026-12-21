// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @title ApprovalQuorum
/// @notice M-of-N approval for privileged operations (controls CTL-03 and CTL-04, Module 04). A requester submits
///         one call together with EIP-712 signatures from at least `threshold` distinct approvers. In the governed
///         deployment this contract is the only proposer of the TimelockController, so every role change, signer
///         rotation, recovery and upgrade needs a quorum first and then waits out the timelock delay.
/// @dev    What an approver's signature covers (the `Operation` struct): target, keccak256 of the exact calldata,
///         the requester, a per-requester nonce and a deadline. The EIP-712 domain adds the chain id and this
///         contract's address. So a signature cannot be:
///         * replayed (nonce is single-use, per requester),
///         * reused on another chain or another quorum contract (domain separation, TM-013),
///         * reused for different calldata (dataHash, TM-014), or by another requester,
///         * kept around for later (deadline, and a deadline more than MAX_VALIDITY ahead is refused).
///         Signatures must be ordered by strictly increasing signer address, which makes a duplicate signature
///         from the same approver impossible to count twice (TM-015). OpenZeppelin's ECDSA rejects malleable
///         (high-s) signatures and never returns address(0) as a valid signer.
///         Requesters and approvers are disjoint sets (separation of duties): nobody approves their own request.
///         Membership, threshold and the target allow-list can only be changed by the quorum itself.
///         Educational code: not audited, holds no real value. Approver keys are simulated (Module 04 README).
contract ApprovalQuorum is EIP712, ReentrancyGuard, LabNetworkGuard {
    /// @dev Field order and types must match backend/app/crypto/approval.py.
    bytes32 public constant OPERATION_TYPEHASH = keccak256(
        "Operation(address target,bytes32 dataHash,address requester,uint256 nonce,uint64 deadline)"
    );

    /// @dev M-of-N means at least two people: a threshold of one would be a single key with extra steps.
    uint256 public constant MIN_THRESHOLD = 2;
    uint256 public constant MAX_APPROVERS = 16;
    /// @dev Approvals older than this cannot be collected: limits how long a leaked signature set stays useful.
    uint64 public constant MAX_VALIDITY = 7 days;

    mapping(address account => bool) public isApprover;
    mapping(address account => bool) public isRequester;
    mapping(address target => bool) public isTargetAllowed;
    mapping(address requester => mapping(uint256 nonce => bool)) public nonceUsed;
    uint256 public approverCount;
    uint256 public threshold;

    event ApproverAdded(address indexed approver);
    event ApproverRemoved(address indexed approver);
    event RequesterAdded(address indexed requester);
    event RequesterRemoved(address indexed requester);
    event ThresholdChanged(uint256 previousThreshold, uint256 newThreshold);
    event TargetAllowed(address indexed target, bool allowed);
    event NonceCancelled(address indexed requester, uint256 indexed nonce);
    /// @dev CTL-41: who asked, who approved, what was called. `approvers` is in signature order.
    event OperationExecuted(
        bytes32 indexed operationHash,
        address indexed requester,
        address indexed target,
        uint256 nonce,
        bytes4 selector,
        address[] approvers
    );

    error ApprovalQuorum__OnlySelf();
    error ApprovalQuorum__ZeroAddress();
    error ApprovalQuorum__NotRequester(address caller);
    error ApprovalQuorum__TargetNotAllowed(address target);
    error ApprovalQuorum__Expired(uint64 deadline, uint256 nowTs);
    error ApprovalQuorum__DeadlineTooFar(uint64 deadline, uint256 maxDeadline);
    error ApprovalQuorum__NonceUsed(address requester, uint256 nonce);
    error ApprovalQuorum__InvalidSignature(uint256 index, ECDSA.RecoverError reason, bytes32 detail);
    error ApprovalQuorum__NotApprover(address signer);
    error ApprovalQuorum__SignersNotStrictlyIncreasing(address previous, address signer);
    error ApprovalQuorum__BelowThreshold(uint256 valid, uint256 threshold);
    error ApprovalQuorum__InvalidThreshold(uint256 threshold, uint256 approverCount);
    error ApprovalQuorum__AlreadyMember(address account);
    error ApprovalQuorum__NotMember(address account);
    error ApprovalQuorum__TooManyApprovers();
    error ApprovalQuorum__RoleConflict(address account);

    modifier onlySelf() {
        if (msg.sender != address(this)) revert ApprovalQuorum__OnlySelf();
        _;
    }

    constructor(
        address[] memory approvers,
        address[] memory requesters,
        uint256 threshold_,
        address[] memory initialTargets
    ) EIP712("RWA Lab Approval Quorum", "1") {
        for (uint256 i = 0; i < approvers.length; ++i) {
            _addApprover(approvers[i]);
        }
        for (uint256 i = 0; i < requesters.length; ++i) {
            _addRequester(requesters[i]);
        }
        _setThreshold(threshold_);
        for (uint256 i = 0; i < initialTargets.length; ++i) {
            _setTargetAllowed(initialTargets[i], true);
        }
    }

    // ------------------------------------------------------------------ execution (CTL-03, CTL-04)

    /// @notice Execute `data` on `target` if enough distinct approvers signed exactly this operation.
    /// @param  signatures 65-byte ECDSA signatures over `operationDigest(...)`, sorted by signer address.
    /// @dev address(0) can never pass the allow-list check (setTargetAllowed refuses it).
    function execute(
        // forge-lint: disable-next-line(missing-zero-check)
        address target,
        bytes calldata data,
        uint256 nonce,
        uint64 deadline,
        bytes[] calldata signatures
    ) external nonReentrant returns (bytes memory result) {
        if (!isRequester[msg.sender]) {
            revert ApprovalQuorum__NotRequester(msg.sender);
        }
        if (target != address(this) && !isTargetAllowed[target]) {
            revert ApprovalQuorum__TargetNotAllowed(target);
        }
        if (block.timestamp > deadline) revert ApprovalQuorum__Expired(deadline, block.timestamp);
        if (deadline > block.timestamp + MAX_VALIDITY) {
            revert ApprovalQuorum__DeadlineTooFar(deadline, block.timestamp + MAX_VALIDITY);
        }
        if (nonceUsed[msg.sender][nonce]) revert ApprovalQuorum__NonceUsed(msg.sender, nonce);

        bytes32 digest = operationDigest(target, keccak256(data), msg.sender, nonce, deadline);
        address[] memory approvers = _checkSignatures(digest, signatures);

        // Effects before the external call: the nonce is spent even if the call re-enters.
        nonceUsed[msg.sender][nonce] = true;
        // Truncation is the intent: only the 4-byte function selector is logged.
        // forge-lint: disable-next-line(unsafe-typecast)
        emit OperationExecuted(digest, msg.sender, target, nonce, bytes4(data), approvers);

        bool ok;
        (ok, result) = target.call(data);
        if (!ok) {
            assembly ("memory-safe") {
                revert(add(result, 0x20), mload(result))
            }
        }
    }

    /// @notice A requester can withdraw a request whose approvals are already collected but not yet used.
    function cancelNonce(uint256 nonce) external {
        if (!isRequester[msg.sender]) revert ApprovalQuorum__NotRequester(msg.sender);
        if (nonceUsed[msg.sender][nonce]) revert ApprovalQuorum__NonceUsed(msg.sender, nonce);
        nonceUsed[msg.sender][nonce] = true;
        emit NonceCancelled(msg.sender, nonce);
    }

    /// @notice The EIP-712 digest each approver signs. Bound to this contract and this chain.
    function operationDigest(
        address target,
        bytes32 dataHash,
        address requester,
        uint256 nonce,
        uint64 deadline
    ) public view returns (bytes32) {
        return _hashTypedDataV4(
            keccak256(abi.encode(OPERATION_TYPEHASH, target, dataHash, requester, nonce, deadline))
        );
    }

    function domainSeparator() external view returns (bytes32) {
        return _domainSeparatorV4();
    }

    // ------------------------------------------------------------------ membership (only via the quorum itself)

    function addApprover(address account) external onlySelf {
        _addApprover(account);
    }

    function removeApprover(address account) external onlySelf {
        if (!isApprover[account]) revert ApprovalQuorum__NotMember(account);
        if (approverCount - 1 < threshold) {
            revert ApprovalQuorum__InvalidThreshold(threshold, approverCount - 1);
        }
        isApprover[account] = false;
        approverCount -= 1;
        emit ApproverRemoved(account);
    }

    function addRequester(address account) external onlySelf {
        _addRequester(account);
    }

    function removeRequester(address account) external onlySelf {
        if (!isRequester[account]) revert ApprovalQuorum__NotMember(account);
        isRequester[account] = false;
        emit RequesterRemoved(account);
    }

    function setThreshold(uint256 newThreshold) external onlySelf {
        _setThreshold(newThreshold);
    }

    function setTargetAllowed(address target, bool allowed) external onlySelf {
        _setTargetAllowed(target, allowed);
    }

    // ------------------------------------------------------------------ internals

    function _checkSignatures(bytes32 digest, bytes[] calldata signatures)
        private
        view
        returns (address[] memory signers)
    {
        uint256 n = signatures.length;
        if (n < threshold) revert ApprovalQuorum__BelowThreshold(n, threshold);
        signers = new address[](n);
        address previous = address(0);
        for (uint256 i = 0; i < n; ++i) {
            (address signer, ECDSA.RecoverError err, bytes32 detail) =
                ECDSA.tryRecoverCalldata(digest, signatures[i]);
            if (err != ECDSA.RecoverError.NoError) revert ApprovalQuorum__InvalidSignature(i, err, detail);
            if (!isApprover[signer]) revert ApprovalQuorum__NotApprover(signer);
            if (signer <= previous) revert ApprovalQuorum__SignersNotStrictlyIncreasing(previous, signer);
            previous = signer;
            signers[i] = signer;
        }
    }

    function _addApprover(address account) private {
        if (account == address(0)) revert ApprovalQuorum__ZeroAddress();
        if (isApprover[account]) revert ApprovalQuorum__AlreadyMember(account);
        if (isRequester[account]) revert ApprovalQuorum__RoleConflict(account);
        if (approverCount == MAX_APPROVERS) revert ApprovalQuorum__TooManyApprovers();
        isApprover[account] = true;
        approverCount += 1;
        emit ApproverAdded(account);
    }

    function _addRequester(address account) private {
        if (account == address(0)) revert ApprovalQuorum__ZeroAddress();
        if (isRequester[account]) revert ApprovalQuorum__AlreadyMember(account);
        if (isApprover[account]) revert ApprovalQuorum__RoleConflict(account);
        isRequester[account] = true;
        emit RequesterAdded(account);
    }

    function _setTargetAllowed(address target, bool allowed) private {
        if (target == address(0)) revert ApprovalQuorum__ZeroAddress();
        isTargetAllowed[target] = allowed;
        emit TargetAllowed(target, allowed);
    }

    function _setThreshold(uint256 newThreshold) private {
        if (newThreshold < MIN_THRESHOLD || newThreshold > approverCount) {
            revert ApprovalQuorum__InvalidThreshold(newThreshold, approverCount);
        }
        emit ThresholdChanged(threshold, newThreshold);
        threshold = newThreshold;
    }
}

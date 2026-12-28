// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {SeparationOfDuties} from "../governance/SeparationOfDuties.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @notice The mint/burn surface shared by RWAToken and BridgedRWAToken.
interface IMintBurn {
    function mint(address to, uint256 amount) external;
    function burn(address from, uint256 amount) external;
}

/// @title BridgeEndpoint
/// @notice One side of the lab's two-chain token bridge between local chains 31337 (A) and 31338 (B) (Module 08).
///         No public bridge, no real value.
/// @dev    Modes:
///           LOCK  (chain A, the RWAToken's home): `send` escrows tokens here, an inbound message releases them.
///           BURN  (chain B, BridgedRWAToken):     `send` burns the sender's tokens, an inbound message mints.
///         So A->B is lock-and-mint and B->A is burn-and-release; two BURN endpoints give burn-and-mint.
///         Controls:
///         * CTL-19 a message is authenticated by M-of-N attester signatures (EIP-712, domain = THIS endpoint
///           and chain, so a signature for one destination is useless on another), must come from the single
///           registered peer endpoint on the registered peer chain, and is processed at most once: its id is the
///           EIP-712 struct hash of all fields including the source nonce, so a replay or a duplicate delivery
///           hits `processed[id]`.
///         * CTL-20 supply conservation: `totalLocked` (LOCK) or the bridged token's supply (BURN) changes only
///           together with a message; `maxPerMessage` bounds what one forged or mistaken message can do.
///         * Finality (CTL-38) is the attesters' job: they sign only after the source event has the configured
///           number of confirmations and matches a second RPC (backend/app/services/bridge_relayer.py). The
///           contract cannot see the other chain and says so.
///         * CTL-07: an independent pauser can stop both directions; unpause needs governance.
///         Educational code: not audited, holds no real value.
contract BridgeEndpoint is EIP712, SeparationOfDuties, Pausable, ReentrancyGuard, LabNetworkGuard {
    using SafeERC20 for IERC20;

    bytes32 public constant PAUSER_ROLE = keccak256("PAUSER_ROLE");
    bytes32 public constant MESSAGE_TYPEHASH = keccak256(
        "BridgeMessage(uint256 srcChainId,address srcEndpoint,uint256 dstChainId,address dstEndpoint,uint64 nonce,address sender,address recipient,uint256 amount)"
    );
    uint256 public constant MIN_THRESHOLD = 2;
    uint256 public constant MAX_ATTESTERS = 16;

    enum Mode {
        Lock,
        Burn
    }

    struct Message {
        uint256 srcChainId;
        address srcEndpoint;
        uint256 dstChainId;
        address dstEndpoint;
        uint64 nonce;
        address sender;
        address recipient;
        uint256 amount;
    }

    Mode public immutable mode;
    address public immutable token;
    uint256 public immutable peerChainId;

    /// @notice The endpoint on the peer chain. Set once: in the constructor if already deployed, else by the admin.
    address public peerEndpoint;
    uint64 public outboundNonce;
    /// @notice LOCK mode: tokens escrowed for the other chain (sent minus released).
    uint256 public totalLocked;
    uint256 public maxPerMessage;

    mapping(address => bool) public isAttester;
    uint256 public attesterCount;
    uint256 public threshold;
    mapping(bytes32 id => bool) public processed;

    event MessageSent(
        bytes32 indexed id,
        uint64 indexed nonce,
        address indexed sender,
        address recipient,
        uint256 amount,
        uint256 dstChainId,
        address dstEndpoint
    );
    event MessageProcessed(
        bytes32 indexed id,
        uint64 indexed nonce,
        address indexed recipient,
        uint256 amount,
        address[] attesters
    );
    event PeerSet(uint256 chainId, address endpoint);
    event AttesterSet(address indexed attester, bool active);
    event ThresholdChanged(uint256 threshold);
    event MaxPerMessageChanged(uint256 maxPerMessage);

    error BridgeEndpoint__ZeroAddress();
    error BridgeEndpoint__ZeroAmount();
    error BridgeEndpoint__PeerNotSet();
    error BridgeEndpoint__PeerAlreadySet();
    error BridgeEndpoint__InvalidPeerChain(uint256 chainId);
    error BridgeEndpoint__WrongDestination(uint256 chainId, address endpoint);
    error BridgeEndpoint__UnknownSource(uint256 chainId, address endpoint);
    error BridgeEndpoint__AlreadyProcessed(bytes32 id);
    error BridgeEndpoint__AboveMaxPerMessage(uint256 amount, uint256 maxPerMessage);
    error BridgeEndpoint__InvalidSignature(uint256 index, ECDSA.RecoverError reason, bytes32 detail);
    error BridgeEndpoint__NotAttester(address signer);
    error BridgeEndpoint__SignersNotStrictlyIncreasing(address previous, address signer);
    error BridgeEndpoint__BelowThreshold(uint256 valid, uint256 threshold);
    error BridgeEndpoint__InvalidThreshold(uint256 threshold, uint256 attesterCount);
    error BridgeEndpoint__TooManyAttesters();

    constructor(
        address admin,
        address pauser,
        Mode mode_,
        address token_,
        uint256 peerChainId_,
        address peerEndpoint_,
        address[] memory attesters,
        uint256 threshold_,
        uint256 maxPerMessage_
    ) EIP712("RWA Lab Bridge Endpoint", "1") {
        if (admin == address(0) || pauser == address(0) || token_ == address(0)) {
            revert BridgeEndpoint__ZeroAddress();
        }
        if (!isLabChain(peerChainId_) || peerChainId_ == block.chainid) {
            revert BridgeEndpoint__InvalidPeerChain(peerChainId_);
        }
        mode = mode_;
        token = token_;
        peerChainId = peerChainId_;
        maxPerMessage = maxPerMessage_;
        if (peerEndpoint_ != address(0)) {
            peerEndpoint = peerEndpoint_;
            emit PeerSet(peerChainId_, peerEndpoint_);
        }
        for (uint256 i = 0; i < attesters.length; ++i) {
            _setAttester(attesters[i], true);
        }
        _setThreshold(threshold_);
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(PAUSER_ROLE, pauser);
    }

    // ------------------------------------------------------------------ outbound

    /// @notice Bridge `amount` of the caller's tokens to `recipient` on the peer chain.
    function send(address recipient, uint256 amount)
        external
        nonReentrant
        whenNotPaused
        returns (bytes32 id)
    {
        if (recipient == address(0)) revert BridgeEndpoint__ZeroAddress();
        if (amount == 0) revert BridgeEndpoint__ZeroAmount();
        if (amount > maxPerMessage) revert BridgeEndpoint__AboveMaxPerMessage(amount, maxPerMessage);
        address peer = peerEndpoint;
        if (peer == address(0)) revert BridgeEndpoint__PeerNotSet();
        uint64 nonce = ++outboundNonce;
        Message memory m =
            Message(block.chainid, address(this), peerChainId, peer, nonce, msg.sender, recipient, amount);
        id = messageId(m);
        emit MessageSent(id, nonce, msg.sender, recipient, amount, peerChainId, peer);
        if (mode == Mode.Lock) {
            totalLocked += amount;
            IERC20(token).safeTransferFrom(msg.sender, address(this), amount);
        } else {
            IMintBurn(token).burn(msg.sender, amount);
        }
    }

    // ------------------------------------------------------------------ inbound

    /// @notice Deliver a message from the peer chain with attester signatures sorted by signer address.
    ///         Anyone may relay; only the signatures matter.
    function receiveMessage(Message calldata m, bytes[] calldata signatures)
        external
        nonReentrant
        whenNotPaused
        returns (bytes32 id)
    {
        if (m.dstChainId != block.chainid || m.dstEndpoint != address(this)) {
            revert BridgeEndpoint__WrongDestination(m.dstChainId, m.dstEndpoint);
        }
        if (m.srcChainId != peerChainId || m.srcEndpoint != peerEndpoint || m.srcEndpoint == address(0)) {
            revert BridgeEndpoint__UnknownSource(m.srcChainId, m.srcEndpoint);
        }
        if (m.recipient == address(0)) revert BridgeEndpoint__ZeroAddress();
        if (m.amount == 0) revert BridgeEndpoint__ZeroAmount();
        if (m.amount > maxPerMessage) revert BridgeEndpoint__AboveMaxPerMessage(m.amount, maxPerMessage);
        id = messageId(m);
        if (processed[id]) revert BridgeEndpoint__AlreadyProcessed(id);
        address[] memory signers = _verify(_hashTypedDataV4(id), signatures);
        processed[id] = true;
        emit MessageProcessed(id, m.nonce, m.recipient, m.amount, signers);
        if (mode == Mode.Lock) {
            totalLocked -= m.amount;
            IERC20(token).safeTransfer(m.recipient, m.amount);
        } else {
            IMintBurn(token).mint(m.recipient, m.amount);
        }
    }

    /// @notice Chain-independent message id: the EIP-712 struct hash. Both chains compute the same value.
    function messageId(Message memory m) public pure returns (bytes32) {
        return keccak256(
            abi.encode(
                MESSAGE_TYPEHASH,
                m.srcChainId,
                m.srcEndpoint,
                m.dstChainId,
                m.dstEndpoint,
                m.nonce,
                m.sender,
                m.recipient,
                m.amount
            )
        );
    }

    /// @notice What attesters sign for delivery to THIS endpoint.
    function attestationDigest(Message calldata m) external view returns (bytes32) {
        return _hashTypedDataV4(messageId(m));
    }

    function domainSeparator() external view returns (bytes32) {
        return _domainSeparatorV4();
    }

    function _verify(bytes32 digest, bytes[] calldata signatures)
        private
        view
        returns (address[] memory signers)
    {
        uint256 n = signatures.length;
        if (n < threshold) revert BridgeEndpoint__BelowThreshold(n, threshold);
        signers = new address[](n);
        address previous = address(0);
        for (uint256 i = 0; i < n; ++i) {
            (address signer, ECDSA.RecoverError err, bytes32 detail) =
                ECDSA.tryRecoverCalldata(digest, signatures[i]);
            if (err != ECDSA.RecoverError.NoError) revert BridgeEndpoint__InvalidSignature(i, err, detail);
            if (!isAttester[signer]) revert BridgeEndpoint__NotAttester(signer);
            if (signer <= previous) revert BridgeEndpoint__SignersNotStrictlyIncreasing(previous, signer);
            previous = signer;
            signers[i] = signer;
        }
    }

    // ------------------------------------------------------------------ governance

    function setPeer(address endpoint) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (endpoint == address(0)) revert BridgeEndpoint__ZeroAddress();
        if (peerEndpoint != address(0)) revert BridgeEndpoint__PeerAlreadySet();
        peerEndpoint = endpoint;
        emit PeerSet(peerChainId, endpoint);
    }

    function setAttester(address attester, bool active) external onlyRole(DEFAULT_ADMIN_ROLE) {
        _setAttester(attester, active);
        if (threshold > attesterCount) revert BridgeEndpoint__InvalidThreshold(threshold, attesterCount);
    }

    function setThreshold(uint256 newThreshold) external onlyRole(DEFAULT_ADMIN_ROLE) {
        _setThreshold(newThreshold);
    }

    function setMaxPerMessage(uint256 newMax) external onlyRole(DEFAULT_ADMIN_ROLE) {
        maxPerMessage = newMax;
        emit MaxPerMessageChanged(newMax);
    }

    function pause() external onlyRole(PAUSER_ROLE) {
        _pause();
    }

    function unpause() external onlyRole(DEFAULT_ADMIN_ROLE) {
        _unpause();
    }

    function _setAttester(address attester, bool active) private {
        if (attester == address(0)) revert BridgeEndpoint__ZeroAddress();
        if (isAttester[attester] == active) return;
        if (active && attesterCount == MAX_ATTESTERS) revert BridgeEndpoint__TooManyAttesters();
        isAttester[attester] = active;
        attesterCount = active ? attesterCount + 1 : attesterCount - 1;
        emit AttesterSet(attester, active);
    }

    function _setThreshold(uint256 t) private {
        if (t < MIN_THRESHOLD || t > attesterCount) {
            revert BridgeEndpoint__InvalidThreshold(t, attesterCount);
        }
        threshold = t;
        emit ThresholdChanged(t);
    }

    function _conflictingRolePairs() internal pure override returns (bytes32[2][] memory p) {
        p = new bytes32[2][](1);
        p[0] = [DEFAULT_ADMIN_ROLE, PAUSER_ROLE];
    }
}

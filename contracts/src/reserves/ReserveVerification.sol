// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {MerkleProof} from "@openzeppelin/contracts/utils/cryptography/MerkleProof.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";
import {AssetRegistry} from "./AssetRegistry.sol";

/// @title ReserveVerification
/// @notice Accepts signed, timestamped reserve attestations from the (simulated) custodian and answers one question
///         for the token: "may supply grow to X right now?" (controls CTL-11 and CTL-12, Module 02).
/// @dev    What an attestation proves, and what it does not:
///         * The custodian key signed this Merkle root and this eligible-reserve total at time `asOf`.
///         * Any single holding can be shown to be part of that root (`verifyHolding`).
///         * It does NOT prove that the custodian listed every liability, priced holdings correctly, or that the
///           assets exist. Those rest on the custodian's honesty and on independent reconciliation (CTL-13).
///         Submission is permissionless: the signature, not the sender, is what is trusted. Sequence numbers and a
///         monotonic `asOf` stop replay of an older (larger) attestation; the freshness window stops a stale one
///         from authorising issuance.
///         Educational code: not audited, holds no real value.
contract ReserveVerification is AccessControl, EIP712, LabNetworkGuard {
    bytes32 public constant RESERVE_ADMIN_ROLE = keccak256("RESERVE_ADMIN_ROLE");

    /// @dev EIP-712 type. Field order and types must match backend/app/crypto/attestation.py.
    bytes32 public constant ATTESTATION_TYPEHASH = keccak256(
        "ReserveAttestation(bytes32 custodianId,uint64 sequence,uint64 asOf,uint32 recordCount,bytes32 merkleRoot,uint256 eligibleReserveValue)"
    );

    /// @dev Bounds for the freshness window an administrator may set.
    uint64 public constant MIN_FRESHNESS_WINDOW = 1 hours;
    uint64 public constant MAX_FRESHNESS_WINDOW = 7 days;

    struct Attestation {
        uint64 sequence;
        uint64 asOf;
        uint32 recordCount;
        bytes32 merkleRoot;
        uint256 eligibleReserveValue;
    }

    /// @dev One custodian position, as committed to in the Merkle tree. Ids are keccak256 of fictional codes.
    struct Holding {
        bytes32 positionId;
        bytes32 assetId;
        bytes32 accountId;
        uint256 quantity;
        uint256 marketValue;
    }

    AssetRegistry public immutable assetRegistry;
    bytes32 public immutable custodianId;

    address public custodianSigner;
    uint64 public freshnessWindow;
    Attestation private _latest;

    event AttestationAccepted(
        uint64 indexed sequence,
        bytes32 indexed merkleRoot,
        uint256 eligibleReserveValue,
        uint64 asOf,
        uint32 recordCount,
        address relayer
    );
    event CustodianSignerChanged(address indexed previousSigner, address indexed newSigner);
    event FreshnessWindowChanged(uint64 previousWindow, uint64 newWindow);

    error ReserveVerification__ZeroAddress();
    error ReserveVerification__InvalidSigner(address recovered);
    error ReserveVerification__UnexpectedSequence(uint64 expected, uint64 provided);
    error ReserveVerification__NotNewer(uint64 latestAsOf, uint64 providedAsOf);
    error ReserveVerification__FutureDated(uint64 asOf, uint256 nowTs);
    error ReserveVerification__Stale(uint64 asOf, uint256 nowTs, uint64 window);
    error ReserveVerification__EmptyAttestation();
    error ReserveVerification__InvalidFreshnessWindow(uint64 window);
    error ReserveVerification__NoFreshAttestation();
    error ReserveVerification__InsufficientReserves(uint256 requestedSupply, uint256 attestedReserves);

    constructor(
        address admin,
        AssetRegistry registry,
        bytes32 custodianId_,
        address signer,
        uint64 freshnessWindow_
    ) EIP712("RWA Lab Reserve Verification", "1") {
        if (admin == address(0) || signer == address(0) || address(registry) == address(0)) {
            revert ReserveVerification__ZeroAddress();
        }
        _checkWindow(freshnessWindow_);
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(RESERVE_ADMIN_ROLE, admin);
        assetRegistry = registry;
        custodianId = custodianId_;
        custodianSigner = signer;
        freshnessWindow = freshnessWindow_;
        emit CustodianSignerChanged(address(0), signer);
        emit FreshnessWindowChanged(0, freshnessWindow_);
    }

    // ------------------------------------------------------------------ attestation intake

    /// @notice Accept the next attestation if the custodian signed it and it is fresh and newer than the last one.
    function submitAttestation(Attestation calldata a, bytes calldata signature) external {
        address recovered = ECDSA.recoverCalldata(attestationDigest(a), signature);
        if (recovered != custodianSigner) revert ReserveVerification__InvalidSigner(recovered);

        Attestation storage latest = _latest;
        if (a.sequence != latest.sequence + 1) {
            revert ReserveVerification__UnexpectedSequence(latest.sequence + 1, a.sequence);
        }
        if (a.asOf <= latest.asOf) revert ReserveVerification__NotNewer(latest.asOf, a.asOf);
        if (a.asOf > block.timestamp) revert ReserveVerification__FutureDated(a.asOf, block.timestamp);
        if (block.timestamp - a.asOf > freshnessWindow) {
            revert ReserveVerification__Stale(a.asOf, block.timestamp, freshnessWindow);
        }
        if (a.recordCount == 0 || a.merkleRoot == bytes32(0)) revert ReserveVerification__EmptyAttestation();

        _latest = a;
        emit AttestationAccepted(
            a.sequence, a.merkleRoot, a.eligibleReserveValue, a.asOf, a.recordCount, msg.sender
        );
    }

    /// @notice EIP-712 digest the custodian signs. Bound to this contract, this chain and this custodian.
    function attestationDigest(Attestation calldata a) public view returns (bytes32) {
        return _hashTypedDataV4(
            keccak256(
                abi.encode(
                    ATTESTATION_TYPEHASH,
                    custodianId,
                    a.sequence,
                    a.asOf,
                    a.recordCount,
                    a.merkleRoot,
                    a.eligibleReserveValue
                )
            )
        );
    }

    function domainSeparator() external view returns (bytes32) {
        return _domainSeparatorV4();
    }

    // ------------------------------------------------------------------ queries used by the token (CTL-11)

    function latestAttestation() external view returns (Attestation memory) {
        return _latest;
    }

    /// @notice True when an attestation exists and is within the freshness window now.
    function isFresh() public view returns (bool) {
        uint64 asOf = _latest.asOf;
        return _latest.sequence != 0 && block.timestamp - asOf <= freshnessWindow;
    }

    /// @notice Attested eligible reserves, and whether they may currently be relied on.
    function attestedReserves() external view returns (uint256 value, bool fresh) {
        return (_latest.eligibleReserveValue, isFresh());
    }

    /// @notice Reverts unless a fresh attestation covers `newTotalSupply`. Called by the token before every mint.
    function requireBacked(uint256 newTotalSupply) external view {
        if (!isFresh()) revert ReserveVerification__NoFreshAttestation();
        uint256 reserves = _latest.eligibleReserveValue;
        if (newTotalSupply > reserves) {
            revert ReserveVerification__InsufficientReserves(newTotalSupply, reserves);
        }
    }

    // ------------------------------------------------------------------ holder / auditor verification

    /// @notice Leaf encoding shared with the Python tree builder. Double hashing (as in OpenZeppelin's
    ///         StandardMerkleTree) means a 64-byte inner node can never be passed off as a leaf.
    function leafHash(Holding calldata h) public pure returns (bytes32) {
        return keccak256(
            bytes.concat(
                keccak256(abi.encode(h.positionId, h.assetId, h.accountId, h.quantity, h.marketValue))
            )
        );
    }

    /// @notice Is `h` part of the latest attested root? Says nothing about holdings left out of the tree.
    function isIncluded(Holding calldata h, bytes32[] calldata proof) public view returns (bool) {
        return MerkleProof.verifyCalldata(proof, _latest.merkleRoot, leafHash(h));
    }

    /// @notice Included in the latest root AND the asset is currently eligible (registered, on, not matured).
    function verifyHolding(Holding calldata h, bytes32[] calldata proof) external view returns (bool) {
        return isIncluded(h, proof) && assetRegistry.isEligible(h.assetId);
    }

    // ------------------------------------------------------------------ administration (Phase 3: behind timelock)

    function setCustodianSigner(address newSigner) external onlyRole(RESERVE_ADMIN_ROLE) {
        if (newSigner == address(0)) revert ReserveVerification__ZeroAddress();
        emit CustodianSignerChanged(custodianSigner, newSigner);
        custodianSigner = newSigner;
    }

    function setFreshnessWindow(uint64 newWindow) external onlyRole(RESERVE_ADMIN_ROLE) {
        _checkWindow(newWindow);
        emit FreshnessWindowChanged(freshnessWindow, newWindow);
        freshnessWindow = newWindow;
    }

    function _checkWindow(uint64 window) private pure {
        if (window < MIN_FRESHNESS_WINDOW || window > MAX_FRESHNESS_WINDOW) {
            revert ReserveVerification__InvalidFreshnessWindow(window);
        }
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @title IdentityRegistry
/// @notice Wallet-to-identity links, trusted claim issuers and eligibility claims (controls CTL-08 and CTL-10,
///         Module 03). An educational approximation of the ERC-3643 identity registry, trusted issuers registry
///         and claim topics registry in one contract; see ADR-0007 for the differences.
/// @dev    Privacy (CTL-10): nothing here is personal data. An identity is a salted 32-byte commitment
///         (`identityRef`) to an off-chain investor record; a claim carries only an opaque `claimRef`. Country is a
///         numeric code needed for transfer rules. There are deliberately no string fields.
///
///         Validity is evaluated when it is used, not when a claim is written: removing an issuer, revoking a claim
///         or reaching expiry takes effect on the very next transfer, without anyone having to clean up claims.
///         Educational code: not audited, holds no real value.
contract IdentityRegistry is AccessControl, LabNetworkGuard {
    /// @dev Onboarding agent: links wallets to identities.
    bytes32 public constant REGISTRAR_ROLE = keccak256("REGISTRAR_ROLE");
    /// @dev Manages the trusted issuer list and which claim topics are required.
    bytes32 public constant ISSUER_ADMIN_ROLE = keccak256("ISSUER_ADMIN_ROLE");

    /// @dev Lab claim topics (bit positions in an issuer's topic mask).
    uint8 public constant TOPIC_KYC = 1;
    uint8 public constant TOPIC_ELIGIBLE_INVESTOR = 2;

    uint8 public constant MAX_REQUIRED_TOPICS = 8;
    /// @dev Bounds the loop that adds up an identity's holdings on every transfer (CTL-09, TM-007).
    uint8 public constant MAX_WALLETS_PER_IDENTITY = 10;
    /// @dev Upper bound on claim lifetime, so a claim cannot be written to last forever.
    uint64 public constant MAX_CLAIM_VALIDITY = 400 days;

    struct Claim {
        address issuer;
        uint64 issuedAt;
        uint64 expiresAt;
        bool revoked;
        bytes32 claimRef;
    }

    struct WalletIdentity {
        bytes32 identityRef;
        uint16 country;
    }

    mapping(address wallet => WalletIdentity) private _wallets;
    /// @dev All wallets currently linked to an identity, so per-identity limits can be evaluated on-chain.
    mapping(bytes32 identityRef => address[] wallets) private _identityWallets;
    mapping(bytes32 identityRef => mapping(uint8 topic => Claim)) private _claims;
    mapping(address issuer => uint256 topicMask) private _issuerTopics;
    uint8[] private _requiredTopics;

    event IdentityRegistered(address indexed wallet, bytes32 indexed identityRef, uint16 country);
    event IdentityRemoved(address indexed wallet, bytes32 indexed identityRef);
    event CountryUpdated(address indexed wallet, uint16 country);
    event TrustedIssuerSet(address indexed issuer, uint256 topicMask);
    event RequiredTopicsSet(uint8[] topics);
    event ClaimIssued(
        bytes32 indexed identityRef,
        uint8 indexed topic,
        address indexed issuer,
        bytes32 claimRef,
        uint64 expiresAt
    );
    event ClaimRevoked(bytes32 indexed identityRef, uint8 indexed topic, address indexed by);

    error IdentityRegistry__ZeroAddress();
    error IdentityRegistry__ZeroRef();
    error IdentityRegistry__AlreadyRegistered(address wallet);
    error IdentityRegistry__NotRegistered(address wallet);
    error IdentityRegistry__TooManyWallets(bytes32 identityRef);
    error IdentityRegistry__UnknownIdentity(bytes32 identityRef);
    error IdentityRegistry__IssuerNotTrusted(address issuer, uint8 topic);
    error IdentityRegistry__InvalidExpiry(uint64 expiresAt);
    error IdentityRegistry__NoClaim(bytes32 identityRef, uint8 topic);
    error IdentityRegistry__NotAuthorisedToRevoke(address caller);
    error IdentityRegistry__InvalidTopics();

    constructor(address admin, address registrar, address issuerAdmin) {
        if (admin == address(0) || registrar == address(0) || issuerAdmin == address(0)) {
            revert IdentityRegistry__ZeroAddress();
        }
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(REGISTRAR_ROLE, registrar);
        _grantRole(ISSUER_ADMIN_ROLE, issuerAdmin);
        _requiredTopics.push(TOPIC_KYC);
        _requiredTopics.push(TOPIC_ELIGIBLE_INVESTOR);
    }

    // ------------------------------------------------------------------ wallets and identities

    function registerIdentity(address wallet, bytes32 identityRef, uint16 country)
        external
        onlyRole(REGISTRAR_ROLE)
    {
        if (wallet == address(0)) revert IdentityRegistry__ZeroAddress();
        if (identityRef == bytes32(0)) revert IdentityRegistry__ZeroRef();
        if (_wallets[wallet].identityRef != bytes32(0)) revert IdentityRegistry__AlreadyRegistered(wallet);
        address[] storage linked = _identityWallets[identityRef];
        if (linked.length >= MAX_WALLETS_PER_IDENTITY) {
            revert IdentityRegistry__TooManyWallets(identityRef);
        }
        _wallets[wallet] = WalletIdentity({identityRef: identityRef, country: country});
        linked.push(wallet);
        emit IdentityRegistered(wallet, identityRef, country);
    }

    function removeIdentity(address wallet) external onlyRole(REGISTRAR_ROLE) {
        bytes32 ref = _wallets[wallet].identityRef;
        if (ref == bytes32(0)) revert IdentityRegistry__NotRegistered(wallet);
        delete _wallets[wallet];
        address[] storage linked = _identityWallets[ref];
        uint256 n = linked.length;
        for (uint256 i; i < n; ++i) {
            if (linked[i] == wallet) {
                linked[i] = linked[n - 1];
                linked.pop();
                break;
            }
        }
        emit IdentityRemoved(wallet, ref);
    }

    function updateCountry(address wallet, uint16 country) external onlyRole(REGISTRAR_ROLE) {
        if (_wallets[wallet].identityRef == bytes32(0)) revert IdentityRegistry__NotRegistered(wallet);
        _wallets[wallet].country = country;
        emit CountryUpdated(wallet, country);
    }

    function identityOf(address wallet) external view returns (bytes32) {
        return _wallets[wallet].identityRef;
    }

    function countryOf(address wallet) external view returns (uint16) {
        return _wallets[wallet].country;
    }

    /// @notice Wallets currently linked to an identity (at most MAX_WALLETS_PER_IDENTITY).
    function walletsOf(bytes32 identityRef) external view returns (address[] memory) {
        return _identityWallets[identityRef];
    }

    function isRegistered(address wallet) public view returns (bool) {
        return _wallets[wallet].identityRef != bytes32(0);
    }

    // ------------------------------------------------------------------ trusted issuers and topics

    /// @notice Set the topics an issuer may attest to. A mask of 0 removes the issuer, which immediately
    ///         invalidates every claim it issued (TM-009).
    function setTrustedIssuer(address issuer, uint256 topicMask) external onlyRole(ISSUER_ADMIN_ROLE) {
        if (issuer == address(0)) revert IdentityRegistry__ZeroAddress();
        emit TrustedIssuerSet(issuer, topicMask);
        // False positive: TrustedIssuerSet above records the change.
        // forge-lint: disable-next-line(missing-events-access-control)
        _issuerTopics[issuer] = topicMask;
    }

    function setRequiredTopics(uint8[] calldata topics) external onlyRole(ISSUER_ADMIN_ROLE) {
        if (topics.length == 0 || topics.length > MAX_REQUIRED_TOPICS) {
            revert IdentityRegistry__InvalidTopics();
        }
        _requiredTopics = topics;
        emit RequiredTopicsSet(topics);
    }

    function requiredTopics() external view returns (uint8[] memory) {
        return _requiredTopics;
    }

    function isTrustedIssuer(address issuer, uint8 topic) public view returns (bool) {
        return (_issuerTopics[issuer] >> topic) & 1 == 1;
    }

    // ------------------------------------------------------------------ claims

    /// @notice A trusted issuer writes (or renews) a claim for an identity that has at least one wallet.
    function issueClaim(bytes32 identityRef, uint8 topic, bytes32 claimRef, uint64 expiresAt) external {
        if (!isTrustedIssuer(msg.sender, topic)) {
            revert IdentityRegistry__IssuerNotTrusted(msg.sender, topic);
        }
        if (_identityWallets[identityRef].length == 0) revert IdentityRegistry__UnknownIdentity(identityRef);
        if (claimRef == bytes32(0)) revert IdentityRegistry__ZeroRef();
        if (expiresAt <= block.timestamp || expiresAt > block.timestamp + MAX_CLAIM_VALIDITY) {
            revert IdentityRegistry__InvalidExpiry(expiresAt);
        }
        // forge-lint: disable-next-line(unsafe-typecast)
        uint64 nowTs = uint64(block.timestamp);
        _claims[identityRef][topic] = Claim({
            issuer: msg.sender, issuedAt: nowTs, expiresAt: expiresAt, revoked: false, claimRef: claimRef
        });
        emit ClaimIssued(identityRef, topic, msg.sender, claimRef, expiresAt);
    }

    /// @notice The issuer of a claim, or the issuer administrator, can revoke it.
    function revokeClaim(bytes32 identityRef, uint8 topic) external {
        Claim storage c = _claims[identityRef][topic];
        if (c.issuer == address(0)) revert IdentityRegistry__NoClaim(identityRef, topic);
        if (msg.sender != c.issuer && !hasRole(ISSUER_ADMIN_ROLE, msg.sender)) {
            revert IdentityRegistry__NotAuthorisedToRevoke(msg.sender);
        }
        c.revoked = true;
        emit ClaimRevoked(identityRef, topic, msg.sender);
    }

    function getClaim(bytes32 identityRef, uint8 topic) external view returns (Claim memory) {
        return _claims[identityRef][topic];
    }

    /// @notice A claim counts only if present, unrevoked, unexpired, and its issuer is trusted for the topic now.
    function isClaimValid(bytes32 identityRef, uint8 topic) public view returns (bool) {
        Claim storage c = _claims[identityRef][topic];
        return c.issuer != address(0) && !c.revoked && block.timestamp < c.expiresAt
            && isTrustedIssuer(c.issuer, topic);
    }

    /// @notice Eligible to receive and hold the restricted token: registered, with every required claim valid.
    function isVerified(address wallet) external view returns (bool) {
        bytes32 ref = _wallets[wallet].identityRef;
        if (ref == bytes32(0)) return false;
        uint256 n = _requiredTopics.length;
        for (uint256 i; i < n; ++i) {
            if (!isClaimValid(ref, _requiredTopics[i])) return false;
        }
        return true;
    }
}

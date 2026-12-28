// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Initializable} from "@openzeppelin/contracts/proxy/utils/Initializable.sol";
import {UUPSUpgradeable} from "@openzeppelin/contracts/proxy/utils/UUPSUpgradeable.sol";
import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @title ProgrammeConfig
/// @notice Terms of the SIMULATED bond programme (coupon, maturity, hash of the terms document) and investor notices.
///         The lab's single upgradeable contract, kept on purpose so Module 05 can teach upgrade safety (CTL-35).
///         The token, registries and reserve contracts stay non-upgradeable: an immutable contract cannot be
///         maliciously upgraded (TM-019), which is the strongest upgrade control there is (ADR-0012).
/// @dev    UUPS proxy pattern (ERC-1967 proxy + upgrade logic in the implementation):
///         * the implementation's constructor locks its initialisers, so nobody can initialise and take over the
///           bare implementation;
///         * `initialize` runs once, through the proxy, and refuses non-lab chains (the proxy has no constructor
///           guard of its own);
///         * `_authorizeUpgrade` needs DEFAULT_ADMIN_ROLE, which the governed deployment gives only to the
///           TimelockController: an upgrade needs M-of-N approval and the timelock delay;
///         * storage layout is snapshotted in contracts/storage-layouts/ and checked by `make storage-layout`
///           (tools/storage-layout/check_layout.py); new versions may only append variables.
///         Educational code: not audited, holds no real value.
contract ProgrammeConfig is Initializable, UUPSUpgradeable, AccessControl, LabNetworkGuard {
    bytes32 public constant ISSUER_ROLE = keccak256("ISSUER_ROLE");
    uint16 public constant MAX_COUPON_BPS = 2_000;

    // Storage: append only. Order and types are frozen by contracts/storage-layouts/ProgrammeConfig.json.
    uint16 public couponBps;
    uint64 public maturity;
    bytes32 public termsHash;
    uint256 public noticeCount;

    event TermsChanged(uint16 couponBps, uint64 maturity, bytes32 indexed termsHash, address indexed by);
    event NoticePublished(uint256 indexed id, bytes32 indexed noticeHash, address indexed by);

    error ProgrammeConfig__ZeroAddress();
    error ProgrammeConfig__InvalidTerms();

    /// @custom:oz-upgrades-unsafe-allow constructor
    constructor() {
        _disableInitializers();
    }

    function initialize(
        address admin,
        address issuer,
        uint16 couponBps_,
        uint64 maturity_,
        bytes32 termsHash_
    ) external initializer {
        if (!isLabChain(block.chainid)) {
            revert LabNetworkGuard__UnsupportedChain(block.chainid);
        }
        if (admin == address(0) || issuer == address(0)) revert ProgrammeConfig__ZeroAddress();
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(ISSUER_ROLE, issuer);
        _setTerms(couponBps_, maturity_, termsHash_);
    }

    /// @notice Change the programme terms. Governance only (timelocked in the governed deployment).
    function setTerms(uint16 couponBps_, uint64 maturity_, bytes32 termsHash_)
        external
        onlyRole(DEFAULT_ADMIN_ROLE)
    {
        _setTerms(couponBps_, maturity_, termsHash_);
    }

    /// @notice Publish the hash of an investor notice (payment dates, record dates). Low risk, so no delay.
    function publishNotice(bytes32 noticeHash) external onlyRole(ISSUER_ROLE) returns (uint256 id) {
        id = ++noticeCount;
        emit NoticePublished(id, noticeHash, msg.sender);
    }

    function version() external pure virtual returns (uint256) {
        return 1;
    }

    function _setTerms(uint16 couponBps_, uint64 maturity_, bytes32 termsHash_) internal {
        if (couponBps_ > MAX_COUPON_BPS || maturity_ <= block.timestamp || termsHash_ == bytes32(0)) {
            revert ProgrammeConfig__InvalidTerms();
        }
        couponBps = couponBps_;
        maturity = maturity_;
        termsHash = termsHash_;
        emit TermsChanged(couponBps_, maturity_, termsHash_, msg.sender);
    }

    function _authorizeUpgrade(address) internal view override onlyRole(DEFAULT_ADMIN_ROLE) {}
}

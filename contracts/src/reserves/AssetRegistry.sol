// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";

/// @title AssetRegistry
/// @notice On-chain reference data for the fictional bonds that may back the token (Module 02).
/// @dev    Holds only what the chain needs to judge eligibility: an opaque asset id, maturity, haircut and an
///         eligibility switch. Descriptive data (issuer, coupon, legal terms) stays in the off-chain register.
///         Asset ids are keccak256 of the lab's fictional asset codes (for example "SIM-GB-2031").
///         Educational code: not audited, holds no real value.
contract AssetRegistry is AccessControl, LabNetworkGuard {
    bytes32 public constant ASSET_MANAGER_ROLE = keccak256("ASSET_MANAGER_ROLE");
    uint16 public constant BPS = 10_000;

    struct Asset {
        bool registered;
        bool eligible;
        uint16 haircutBps;
        uint64 maturity;
    }

    mapping(bytes32 assetId => Asset) private _assets;

    event AssetRegistered(bytes32 indexed assetId, uint64 maturity, uint16 haircutBps);
    event AssetEligibilityChanged(bytes32 indexed assetId, bool eligible);
    event AssetHaircutChanged(bytes32 indexed assetId, uint16 haircutBps);

    error AssetRegistry__ZeroAssetId();
    error AssetRegistry__AlreadyRegistered(bytes32 assetId);
    error AssetRegistry__UnknownAsset(bytes32 assetId);
    error AssetRegistry__MaturityInPast(uint64 maturity);
    error AssetRegistry__HaircutTooHigh(uint16 haircutBps);

    constructor(address admin, address assetManager) {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(ASSET_MANAGER_ROLE, assetManager);
    }

    function registerAsset(bytes32 assetId, uint64 maturity, uint16 haircutBps)
        external
        onlyRole(ASSET_MANAGER_ROLE)
    {
        if (assetId == bytes32(0)) revert AssetRegistry__ZeroAssetId();
        if (_assets[assetId].registered) revert AssetRegistry__AlreadyRegistered(assetId);
        if (maturity <= block.timestamp) revert AssetRegistry__MaturityInPast(maturity);
        if (haircutBps >= BPS) revert AssetRegistry__HaircutTooHigh(haircutBps);
        _assets[assetId] =
            Asset({registered: true, eligible: true, haircutBps: haircutBps, maturity: maturity});
        emit AssetRegistered(assetId, maturity, haircutBps);
    }

    function setEligible(bytes32 assetId, bool eligible) external onlyRole(ASSET_MANAGER_ROLE) {
        if (!_assets[assetId].registered) revert AssetRegistry__UnknownAsset(assetId);
        _assets[assetId].eligible = eligible;
        emit AssetEligibilityChanged(assetId, eligible);
    }

    function setHaircut(bytes32 assetId, uint16 haircutBps) external onlyRole(ASSET_MANAGER_ROLE) {
        if (!_assets[assetId].registered) revert AssetRegistry__UnknownAsset(assetId);
        if (haircutBps >= BPS) revert AssetRegistry__HaircutTooHigh(haircutBps);
        _assets[assetId].haircutBps = haircutBps;
        emit AssetHaircutChanged(assetId, haircutBps);
    }

    function getAsset(bytes32 assetId) external view returns (Asset memory) {
        return _assets[assetId];
    }

    /// @notice Registered, switched on, and not yet matured. A matured bond no longer backs anything.
    function isEligible(bytes32 assetId) public view returns (bool) {
        Asset storage a = _assets[assetId];
        return a.registered && a.eligible && block.timestamp < a.maturity;
    }

    /// @notice Value that counts towards reserves after the haircut; zero for ineligible assets.
    function eligibleValue(bytes32 assetId, uint256 marketValue) external view returns (uint256) {
        if (!isEligible(assetId)) return 0;
        return marketValue * (BPS - _assets[assetId].haircutBps) / BPS;
    }
}

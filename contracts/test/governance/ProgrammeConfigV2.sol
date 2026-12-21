// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {ProgrammeConfig} from "../../src/governance/ProgrammeConfig.sol";
import {Initializable} from "@openzeppelin/contracts/proxy/utils/Initializable.sol";
import {UUPSUpgradeable} from "@openzeppelin/contracts/proxy/utils/UUPSUpgradeable.sol";
import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/// @notice Test-only upgrade target. Correct: inherits V1 unchanged and APPENDS one variable.
contract ProgrammeConfigV2 is ProgrammeConfig {
    uint64 public recordDate;

    event RecordDateSet(uint64 recordDate, address indexed by);

    function setRecordDate(uint64 recordDate_) external onlyRole(ISSUER_ROLE) {
        recordDate = recordDate_;
        emit RecordDateSet(recordDate_, msg.sender);
    }

    function version() external pure override returns (uint256) {
        return 2;
    }
}

/// @notice Test-only, DELIBERATELY BROKEN upgrade target: a copy of V1 where a developer inserted `insertedFee` in
///         the middle of the existing variables. Everything after it now reads the wrong slot. The storage-layout
///         check must reject it (UPG-LAYOUT-03); the Foundry test UPG-SC-07 shows the corruption it would cause.
contract ProgrammeConfigV2BadLayout is Initializable, UUPSUpgradeable, AccessControl {
    uint16 public couponBps;
    uint256 public insertedFee; // WRONG: inserted, should have been appended after noticeCount
    uint64 public maturity;
    bytes32 public termsHash;
    uint256 public noticeCount;

    function _authorizeUpgrade(address) internal view override onlyRole(DEFAULT_ADMIN_ROLE) {}
}

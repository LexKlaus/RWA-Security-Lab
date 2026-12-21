// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {ProgrammeConfig} from "../../src/governance/ProgrammeConfig.sol";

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

/// @notice Test-only, DELIBERATELY BROKEN upgrade target: inserts a variable before the existing ones, so every
///         existing value would be read from the wrong slot. The storage-layout check must reject it
///         (UPG-LAYOUT-02); the Foundry test UPG-SC-07 shows the corruption it would cause.
contract ProgrammeConfigV2BadLayout {
    // Mirrors the V1 storage order with one insertion, which is exactly the mistake under test.
    mapping(bytes32 => uint256) private _rolesPlaceholder; // slot 0 (AccessControl._roles in V1)
    uint256 public insertedFee; // slot 1 - WRONG: V1 keeps couponBps and maturity here
    uint16 public couponBps;
    uint64 public maturity;
    bytes32 public termsHash;
    uint256 public noticeCount;
}

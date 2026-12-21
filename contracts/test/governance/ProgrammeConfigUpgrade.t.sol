// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {GovernedFixture} from "./GovernedFixture.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";
import {Initializable} from "@openzeppelin/contracts/proxy/utils/Initializable.sol";
import {UUPSUpgradeable} from "@openzeppelin/contracts/proxy/utils/UUPSUpgradeable.sol";
import {ERC1967Proxy} from "@openzeppelin/contracts/proxy/ERC1967/ERC1967Proxy.sol";
import {ERC1967Utils} from "@openzeppelin/contracts/proxy/ERC1967/ERC1967Utils.sol";
import {IERC1967} from "@openzeppelin/contracts/interfaces/IERC1967.sol";
import {ProgrammeConfig} from "../../src/governance/ProgrammeConfig.sol";
import {ProgrammeConfigV2, ProgrammeConfigV2BadLayout} from "./ProgrammeConfigV2.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";

/// @notice Module 05 - upgrade safety (CTL-35). Test IDs UPG-SC-xx. The storage-layout half of the control is
///         checked outside Solidity by `make storage-layout` (UPG-LAYOUT-xx).
contract ProgrammeConfigUpgradeTest is GovernedFixture {
    function setUp() public {
        _deployGoverned();
    }

    function _upgradeData(address impl) internal pure returns (bytes memory) {
        return abi.encodeCall(UUPSUpgradeable.upgradeToAndCall, (impl, ""));
    }

    /// UPG-SC-01: the bare implementation cannot be initialised (and so cannot be taken over).
    function test_UPG_SC_01_ImplementationInitializerLocked() public {
        ProgrammeConfig impl = sys.configImplementation;
        vm.prank(attacker);
        vm.expectRevert(Initializable.InvalidInitialization.selector);
        impl.initialize(attacker, attacker, 100, uint64(block.timestamp + 1), keccak256("x"));
    }

    /// UPG-SC-02: the proxy cannot be initialised a second time.
    function test_UPG_SC_02_ProxyInitializesOnce() public {
        vm.prank(attacker);
        vm.expectRevert(Initializable.InvalidInitialization.selector);
        config.initialize(attacker, attacker, 100, uint64(block.timestamp + 1), keccak256("x"));
        assertEq(config.couponBps(), 425);
    }

    /// UPG-SC-03: nobody but the timelock can upgrade - not an approver, the issuer, or the quorum directly.
    function test_UPG_SC_03_UpgradeOnlyByTimelock() public {
        ProgrammeConfigV2 v2 = new ProgrammeConfigV2();
        address[4] memory nope = [approver1, issuer, address(quorum), attacker];
        for (uint256 i = 0; i < nope.length; ++i) {
            vm.prank(nope[i]);
            vm.expectRevert(
                abi.encodeWithSelector(
                    IAccessControl.AccessControlUnauthorizedAccount.selector, nope[i], bytes32(0)
                )
            );
            config.upgradeToAndCall(address(v2), "");
        }
    }

    /// UPG-SC-04: an upgrade through quorum + timelock keeps every stored value and adds the new behaviour.
    function test_UPG_SC_04_GovernedUpgradePreservesState() public {
        vm.prank(issuer);
        config.publishNotice(keccak256("notice-1"));
        bytes32 terms = config.termsHash();
        uint64 maturity = config.maturity();

        ProgrammeConfigV2 v2 = new ProgrammeConfigV2();
        _schedule(address(config), _upgradeData(address(v2)), keccak256("upgrade-v2"));
        vm.warp(vm.getBlockTimestamp() + MIN_DELAY);
        vm.expectEmit(address(config));
        emit IERC1967.Upgraded(address(v2));
        timelock.execute(address(config), 0, _upgradeData(address(v2)), bytes32(0), keccak256("upgrade-v2"));

        ProgrammeConfigV2 upgraded = ProgrammeConfigV2(address(config));
        assertEq(upgraded.version(), 2);
        assertEq(upgraded.couponBps(), 425);
        assertEq(upgraded.maturity(), maturity);
        assertEq(upgraded.termsHash(), terms);
        assertEq(upgraded.noticeCount(), 1);
        assertTrue(upgraded.hasRole(bytes32(0), address(timelock)));
        vm.prank(issuer);
        upgraded.setRecordDate(uint64(block.timestamp + 30 days));
        assertEq(upgraded.recordDate(), uint64(block.timestamp + 30 days));
    }

    /// UPG-SC-05: upgrading to a contract that is not UUPS-compatible is refused (it would brick the proxy).
    function test_UPG_SC_05_NonUupsImplementationRefused() public {
        bytes memory data = _upgradeData(address(token));
        bytes32 salt = keccak256("brick");
        _schedule(address(config), data, salt);
        vm.warp(vm.getBlockTimestamp() + MIN_DELAY);
        vm.expectRevert(
            abi.encodeWithSelector(ERC1967Utils.ERC1967InvalidImplementation.selector, address(token))
        );
        timelock.execute(address(config), 0, data, bytes32(0), salt);
    }

    /// UPG-SC-06: programme terms change only through governance; investor notices are the issuer's, immediately.
    function test_UPG_SC_06_TermsGovernedNoticesByIssuer() public {
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(
                IAccessControl.AccessControlUnauthorizedAccount.selector, issuer, bytes32(0)
            )
        );
        config.setTerms(500, uint64(block.timestamp + 365 days), keccak256("SIM-TERMS-v2"));

        bytes memory data = abi.encodeCall(
            ProgrammeConfig.setTerms, (uint16(500), uint64(START + 365 days), keccak256("SIM-TERMS-v2"))
        );
        _schedule(address(config), data, keccak256("terms-v2"));
        vm.warp(vm.getBlockTimestamp() + MIN_DELAY);
        vm.expectEmit(address(config));
        emit ProgrammeConfig.TermsChanged(
            500, uint64(START + 365 days), keccak256("SIM-TERMS-v2"), address(timelock)
        );
        timelock.execute(address(config), 0, data, bytes32(0), keccak256("terms-v2"));
        assertEq(config.couponBps(), 500);

        vm.expectEmit(address(config));
        emit ProgrammeConfig.NoticePublished(1, keccak256("n"), issuer);
        vm.prank(issuer);
        config.publishNotice(keccak256("n"));
    }

    /// UPG-SC-07: why the layout check matters - a proxy pointed at the badly laid-out version reads garbage.
    function test_UPG_SC_07_BadLayoutCorruptsState() public {
        bytes32 termsBefore = config.termsHash();
        ProgrammeConfigV2BadLayout bad = new ProgrammeConfigV2BadLayout();
        // Bypass governance on purpose by writing the ERC-1967 slot directly: this simulates a careless upgrade.
        vm.store(address(config), ERC1967Utils.IMPLEMENTATION_SLOT, bytes32(uint256(uint160(address(bad)))));
        ProgrammeConfigV2BadLayout view_ = ProgrammeConfigV2BadLayout(address(config));
        bytes32 terms = termsBefore;
        uint64 maturity = uint64(START + 5 * 365 days);
        assertEq(view_.couponBps(), 425, "variables before the insertion still line up");
        assertEq(view_.insertedFee(), uint256(terms), "the terms hash is now read as a fee");
        assertTrue(view_.maturity() != maturity, "maturity read from the wrong slot");
        assertEq(view_.termsHash(), bytes32(0), "terms hash read from an empty slot");
    }

    /// UPG-SC-08: a proxy cannot be initialised on a non-lab chain (the proxy has no constructor guard of its own).
    function test_UPG_SC_08_InitializeRefusesNonLabChain() public {
        ProgrammeConfig impl = sys.configImplementation;
        vm.chainId(1);
        bytes memory init = abi.encodeCall(
            ProgrammeConfig.initialize,
            (address(timelock), issuer, 100, uint64(block.timestamp + 1), keccak256("t"))
        );
        vm.expectRevert(abi.encodeWithSignature("LabNetworkGuard__UnsupportedChain(uint256)", 1));
        new ERC1967Proxy(address(impl), init);
    }

    /// UPG-SC-09: the non-upgradeable core contracts have no upgrade entry point at all (TM-019 by construction).
    function test_UPG_SC_09_CoreContractsNotUpgradeable() public {
        (bool ok,) = address(token).call(_upgradeData(address(1)));
        assertFalse(ok);
        (ok,) = address(rv).call(_upgradeData(address(1)));
        assertFalse(ok);
        assertEq(vm.load(address(token), ERC1967Utils.IMPLEMENTATION_SLOT), bytes32(0));
        RWAToken t = token;
        assertTrue(address(t).code.length > 0);
    }
}

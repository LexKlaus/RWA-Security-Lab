// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {GovernedFixture} from "../governance/GovernedFixture.sol";
import {ApprovalQuorum} from "../../src/governance/ApprovalQuorum.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {RWAToken} from "../../src/token/RWAToken.sol";
import {ReserveVerification} from "../../src/reserves/ReserveVerification.sol";

/// @notice Module 04 - M-of-N approval (CTL-03) and EIP-712 signature integrity (CTL-04). Test IDs SIG-SC-xx.
///         Every negative test uses otherwise valid approvals, so the revert comes from the control under test.
contract ApprovalQuorumTest is GovernedFixture {
    uint256 internal constant RESERVES = 1_000_000e6;

    function setUp() public {
        _deployGoverned();
        _attest(RESERVES);
    }

    function _mintData(address to, uint256 amount) internal pure returns (bytes memory) {
        return abi.encodeCall(RWAToken.mint, (to, amount));
    }

    function _sigs(bytes memory data, uint256 nonce, uint64 deadline, uint256[] memory pks)
        internal
        view
        returns (bytes[] memory)
    {
        return _approvals(quorum, address(token), data, issuer, nonce, deadline, pks);
    }

    // ------------------------------------------------------------------ happy path

    /// SIG-SC-01: two of three approvers sign; the requester executes; the mint happens and both the quorum and the
    ///            token record who acted (CTL-41).
    function test_SIG_SC_01_TwoOfThreeApprovalExecutes() public {
        bytes memory data = _mintData(alice, 100e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver3Pk));
        bytes32 digest = quorum.operationDigest(address(token), keccak256(data), issuer, 1, deadline);
        address[] memory expectedApprovers = new address[](2);
        (expectedApprovers[0], expectedApprovers[1]) =
            approver1 < approver3 ? (approver1, approver3) : (approver3, approver1);

        vm.expectEmit(address(quorum));
        emit ApprovalQuorum.OperationExecuted(
            digest, issuer, address(token), 1, RWAToken.mint.selector, expectedApprovers
        );
        vm.expectEmit(address(token));
        emit RWAToken.Issued(alice, 100e6, address(quorum));
        vm.prank(issuer);
        quorum.execute(address(token), data, 1, deadline, sigs);

        assertEq(token.balanceOf(alice), 100e6);
        assertTrue(quorum.nonceUsed(issuer, 1));
    }

    // ------------------------------------------------------------------ quorum (CTL-03, TM-015)

    /// SIG-SC-02: one valid approval is not enough.
    function test_SIG_SC_02_BelowThresholdRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint256[] memory one = new uint256[](1);
        one[0] = approver1Pk;
        bytes[] memory sigs = _sigs(data, 1, _deadline(), one);
        vm.prank(issuer);
        vm.expectRevert(abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__BelowThreshold.selector, 1, 2));
        quorum.execute(address(token), data, 1, _deadline(), sigs);
    }

    /// SIG-SC-03: the same approver's signature twice is not two approvals.
    function test_SIG_SC_03_DuplicateApproverCountedOnce() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver1Pk));
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(
                ApprovalQuorum.ApprovalQuorum__SignersNotStrictlyIncreasing.selector, approver1, approver1
            )
        );
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-04: signatures out of order are refused (ordering is what makes duplicates detectable cheaply).
    function test_SIG_SC_04_UnsortedSignaturesRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        (sigs[0], sigs[1]) = (sigs[1], sigs[0]);
        vm.prank(issuer);
        vm.expectPartialRevert(ApprovalQuorum.ApprovalQuorum__SignersNotStrictlyIncreasing.selector);
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-05: a valid signature from someone who is not an approver does not count.
    function test_SIG_SC_05_NonApproverSignatureRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, outsiderPk));
        vm.prank(issuer);
        vm.expectRevert(abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__NotApprover.selector, outsider));
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-06: requesters and approvers are disjoint, so a requester can never approve their own request,
    ///            and the quorum itself cannot be talked into making a requester an approver (SR-06).
    function test_SIG_SC_06_RequesterCannotApprove() public {
        uint256 issuerPk = uint256(keccak256("rwa-lab:issuer-as-approver"));
        address issuerKey = vm.addr(issuerPk);
        // Make that key a requester through the quorum, then try to also make it an approver.
        _quorumExec(address(quorum), abi.encodeCall(ApprovalQuorum.addRequester, (issuerKey)));
        assertTrue(quorum.isRequester(issuerKey));
        uint256 nonce = nextNonce++;
        bytes memory data = abi.encodeCall(ApprovalQuorum.addApprover, (issuerKey));
        bytes[] memory sigs = _approvals(
            quorum, address(quorum), data, issuer, nonce, _deadline(), _pks(approver1Pk, approver2Pk)
        );
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__RoleConflict.selector, issuerKey)
        );
        quorum.execute(address(quorum), data, nonce, _deadline(), sigs);

        // And its own signature on its own request is just a non-approver signature.
        bytes memory mint = _mintData(alice, 1e6);
        bytes[] memory selfSigs =
            _approvals(quorum, address(token), mint, issuerKey, 7, _deadline(), _pks(approver1Pk, issuerPk));
        vm.prank(issuerKey);
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__NotApprover.selector, issuerKey)
        );
        quorum.execute(address(token), mint, 7, _deadline(), selfSigs);
    }

    // ------------------------------------------------------------------ signature integrity (CTL-04, TM-013/014)

    /// SIG-SC-07: a used approval set cannot be replayed.
    function test_SIG_SC_07_ReplayRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.startPrank(issuer);
        quorum.execute(address(token), data, 1, deadline, sigs);
        vm.expectRevert(abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__NonceUsed.selector, issuer, 1));
        quorum.execute(address(token), data, 1, deadline, sigs);
        vm.stopPrank();
        assertEq(token.balanceOf(alice), 1e6);
    }

    /// SIG-SC-08: approvals for one calldata do not authorise different calldata (amount or recipient changed).
    function test_SIG_SC_08_ModifiedPayloadRejected() public {
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(_mintData(alice, 1e6), 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.startPrank(issuer);
        vm.expectPartialRevert(ApprovalQuorum.ApprovalQuorum__NotApprover.selector);
        quorum.execute(address(token), _mintData(alice, 900_000e6), 1, deadline, sigs);
        vm.expectPartialRevert(ApprovalQuorum.ApprovalQuorum__NotApprover.selector);
        quorum.execute(address(token), _mintData(bob, 1e6), 1, deadline, sigs);
        vm.stopPrank();
    }

    /// SIG-SC-09: an expired approval cannot be used, even one second late.
    function test_SIG_SC_09_ExpiredRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.warp(uint256(deadline) + 1);
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(
                ApprovalQuorum.ApprovalQuorum__Expired.selector, deadline, uint256(deadline) + 1
            )
        );
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-10: approvals with a deadline more than MAX_VALIDITY ahead are refused (no "forever" approvals).
    function test_SIG_SC_10_LongLivedApprovalRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = uint64(block.timestamp + 7 days + 1);
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.prank(issuer);
        vm.expectPartialRevert(ApprovalQuorum.ApprovalQuorum__DeadlineTooFar.selector);
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-11: approvals signed for chain 31338 are useless on chain 31337 (domain separation by chain id).
    function test_SIG_SC_11_WrongChainIdRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes32 here = quorum.domainSeparator();
        vm.chainId(31338);
        assertTrue(quorum.domainSeparator() != here, "separator must change with chain id");
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.chainId(31337);
        vm.prank(issuer);
        vm.expectPartialRevert(ApprovalQuorum.ApprovalQuorum__NotApprover.selector);
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-12: approvals for one quorum contract are useless on another with the same approvers
    ///            (domain separation by verifying contract).
    function test_SIG_SC_12_WrongVerifyingContractRejected() public {
        address[] memory approvers = new address[](3);
        (approvers[0], approvers[1], approvers[2]) = (approver1, approver2, approver3);
        address[] memory requesters = new address[](1);
        requesters[0] = issuer;
        address[] memory targets = new address[](1);
        targets[0] = address(token);
        ApprovalQuorum other = new ApprovalQuorum(approvers, requesters, 2, targets);

        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigsForOther =
            _approvals(other, address(token), data, issuer, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.prank(issuer);
        vm.expectPartialRevert(ApprovalQuorum.ApprovalQuorum__NotApprover.selector);
        quorum.execute(address(token), data, 1, deadline, sigsForOther);
    }

    /// SIG-SC-13: approvals are bound to the requester; another requester cannot use them.
    function test_SIG_SC_13_ApprovalBoundToRequester() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.prank(issuer2);
        vm.expectPartialRevert(ApprovalQuorum.ApprovalQuorum__NotApprover.selector);
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-14: a malleable (high-s) twin of a valid signature is refused.
    function test_SIG_SC_14_MalleableSignatureRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes32 digest = quorum.operationDigest(address(token), keccak256(data), issuer, 1, deadline);
        uint256[] memory sorted = _sortByAddress(_pks(approver1Pk, approver2Pk));
        bytes[] memory sigs = new bytes[](2);
        sigs[0] = _sig(sorted[0], digest);
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(sorted[1], digest);
        uint256 n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141;
        sigs[1] = abi.encodePacked(r, bytes32(n - uint256(s)), v == 27 ? uint8(28) : uint8(27));
        assertEq(ecrecover(digest, v == 27 ? 28 : 27, r, bytes32(n - uint256(s))), vm.addr(sorted[1]));
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(
                ApprovalQuorum.ApprovalQuorum__InvalidSignature.selector,
                1,
                ECDSA.RecoverError.InvalidSignatureS,
                bytes32(n - uint256(s))
            )
        );
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-15: malformed signatures (wrong length, all zero) are refused, never treated as address(0).
    function test_SIG_SC_15_MalformedSignatureRejected() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        sigs[1] = new bytes(64);
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(
                ApprovalQuorum.ApprovalQuorum__InvalidSignature.selector,
                1,
                ECDSA.RecoverError.InvalidSignatureLength,
                bytes32(uint256(64))
            )
        );
        quorum.execute(address(token), data, 1, deadline, sigs);
        sigs[1] = new bytes(65);
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(
                ApprovalQuorum.ApprovalQuorum__InvalidSignature.selector,
                1,
                ECDSA.RecoverError.InvalidSignature,
                bytes32(0)
            )
        );
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-16: only registered requesters may submit, even with perfect approvals in hand.
    function test_SIG_SC_16_OnlyRequesterMaySubmit() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs =
            _approvals(quorum, address(token), data, attacker, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.prank(attacker);
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__NotRequester.selector, attacker)
        );
        quorum.execute(address(token), data, 1, deadline, sigs);
    }

    /// SIG-SC-17: the quorum only calls allow-listed targets.
    function test_SIG_SC_17_TargetAllowList() public {
        bytes memory data = abi.encodeCall(ReserveVerification.setCustodianSigner, (attacker));
        uint64 deadline = _deadline();
        bytes[] memory sigs =
            _approvals(quorum, address(rv), data, issuer, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__TargetNotAllowed.selector, address(rv))
        );
        quorum.execute(address(rv), data, 1, deadline, sigs);
    }

    /// SIG-SC-18: a requester can withdraw a request whose approvals are collected but unused.
    function test_SIG_SC_18_CancelledRequestUnusable() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.expectEmit(address(quorum));
        emit ApprovalQuorum.NonceCancelled(issuer, 1);
        vm.startPrank(issuer);
        quorum.cancelNonce(1);
        vm.expectRevert(abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__NonceUsed.selector, issuer, 1));
        quorum.execute(address(token), data, 1, deadline, sigs);
        vm.stopPrank();
    }

    /// SIG-SC-19: membership and threshold change only through the quorum itself, within safe bounds.
    function test_SIG_SC_19_MembershipOnlyViaQuorum() public {
        vm.prank(approver1);
        vm.expectRevert(ApprovalQuorum.ApprovalQuorum__OnlySelf.selector);
        quorum.addApprover(attacker);
        vm.prank(issuer);
        vm.expectRevert(ApprovalQuorum.ApprovalQuorum__OnlySelf.selector);
        quorum.setThreshold(2);

        // Threshold 1 is not M-of-N; threshold 4 of 3 would lock the quorum.
        uint256 nonce = nextNonce++;
        bytes memory low = abi.encodeCall(ApprovalQuorum.setThreshold, (1));
        bytes[] memory sigs = _approvals(
            quorum, address(quorum), low, issuer, nonce, _deadline(), _pks(approver1Pk, approver2Pk)
        );
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__InvalidThreshold.selector, 1, 3)
        );
        quorum.execute(address(quorum), low, nonce, _deadline(), sigs);

        _quorumExec(address(quorum), abi.encodeCall(ApprovalQuorum.setThreshold, (3)));
        assertEq(quorum.threshold(), 3);
        // Removing an approver would now leave 2 < threshold 3.
        nonce = nextNonce++;
        bytes memory rm = abi.encodeCall(ApprovalQuorum.removeApprover, (approver3));
        uint256[] memory all = new uint256[](3);
        (all[0], all[1], all[2]) = (approver1Pk, approver2Pk, approver3Pk);
        sigs = _approvals(quorum, address(quorum), rm, issuer, nonce, _deadline(), all);
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__InvalidThreshold.selector, 3, 2)
        );
        quorum.execute(address(quorum), rm, nonce, _deadline(), sigs);
    }

    /// SIG-SC-20: if the approved call fails, everything reverts and the nonce stays unused, so the same approval
    ///            works once the business condition is met (here: reserves re-attested higher).
    function test_SIG_SC_20_FailedCallBubblesAndKeepsNonce() public {
        bytes memory data = _mintData(alice, RESERVES + 1);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        vm.prank(issuer);
        vm.expectPartialRevert(ReserveVerification.ReserveVerification__InsufficientReserves.selector);
        quorum.execute(address(token), data, 1, deadline, sigs);
        assertFalse(quorum.nonceUsed(issuer, 1));

        vm.warp(vm.getBlockTimestamp() + 1 hours);
        _attest(RESERVES * 2);
        vm.prank(issuer);
        quorum.execute(address(token), data, 1, deadline, sigs);
        assertEq(token.balanceOf(alice), RESERVES + 1);
    }

    /// SIG-SC-21: removing an approver revokes their outstanding signatures at once.
    function test_SIG_SC_21_RemovedApproverNoLongerCounts() public {
        bytes memory data = _mintData(alice, 1e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 100, deadline, _pks(approver1Pk, approver2Pk));
        _quorumExec(address(quorum), abi.encodeCall(ApprovalQuorum.removeApprover, (approver2)));
        vm.prank(issuer);
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__NotApprover.selector, approver2)
        );
        quorum.execute(address(token), data, 100, deadline, sigs);
    }

    /// SIG-SC-22: invalid constructor configurations are refused (threshold 1, requester also approver).
    function test_SIG_SC_22_ConstructorRejectsUnsafeSetup() public {
        address[] memory approvers = new address[](2);
        (approvers[0], approvers[1]) = (approver1, approver2);
        address[] memory requesters = new address[](1);
        requesters[0] = approver1;
        address[] memory none = new address[](0);
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__RoleConflict.selector, approver1)
        );
        new ApprovalQuorum(approvers, requesters, 2, none);
        requesters[0] = issuer;
        vm.expectRevert(
            abi.encodeWithSelector(ApprovalQuorum.ApprovalQuorum__InvalidThreshold.selector, 1, 2)
        );
        new ApprovalQuorum(approvers, requesters, 1, none);
        vm.chainId(1);
        vm.expectRevert(abi.encodeWithSignature("LabNetworkGuard__UnsupportedChain(uint256)", 1));
        new ApprovalQuorum(approvers, requesters, 2, none);
    }

    // ------------------------------------------------------------------ fuzz

    /// SIG-SC-F1: flipping any single byte of approved calldata never executes.
    function testFuzz_SIG_SC_F1_AnyCalldataChangeRejected(uint256 position, uint8 mask) public {
        mask = uint8(bound(mask, 1, 255));
        bytes memory data = _mintData(alice, 5e6);
        uint64 deadline = _deadline();
        bytes[] memory sigs = _sigs(data, 1, deadline, _pks(approver1Pk, approver2Pk));
        position = bound(position, 0, data.length - 1);
        data[position] = bytes1(uint8(data[position]) ^ mask);
        vm.prank(issuer);
        (bool ok,) = address(quorum)
            .call(abi.encodeCall(ApprovalQuorum.execute, (address(token), data, 1, deadline, sigs)));
        assertFalse(ok);
        assertEq(token.totalSupply(), 0);
    }

    /// SIG-SC-F2: any nonce, any deadline inside the window: approvals execute exactly once.
    function testFuzz_SIG_SC_F2_ExactlyOnce(uint256 nonce, uint64 validFor) public {
        validFor = uint64(bound(validFor, 0, 7 days));
        uint64 deadline = uint64(block.timestamp) + validFor;
        bytes memory data = _mintData(bob, 2e6);
        bytes[] memory sigs = _sigs(data, nonce, deadline, _pks(approver2Pk, approver3Pk));
        vm.startPrank(issuer);
        quorum.execute(address(token), data, nonce, deadline, sigs);
        (bool again,) = address(quorum)
            .call(abi.encodeCall(ApprovalQuorum.execute, (address(token), data, nonce, deadline, sigs)));
        vm.stopPrank();
        assertFalse(again);
        assertEq(token.balanceOf(bob), 2e6);
    }

    /// SIG-SC-F3: approvals from keys outside the approver set never reach the threshold.
    function testFuzz_SIG_SC_F3_OutsiderKeysNeverCount(uint256 pkA, uint256 pkB) public {
        uint256 order = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141;
        pkA = bound(pkA, 1, order - 1);
        pkB = bound(pkB, 1, order - 1);
        vm.assume(pkA != pkB);
        vm.assume(!quorum.isApprover(vm.addr(pkA)) || !quorum.isApprover(vm.addr(pkB)));
        bytes memory data = _mintData(alice, 1e6);
        bytes[] memory sigs = _sigs(data, 1, _deadline(), _pks(pkA, pkB));
        vm.prank(issuer);
        (bool ok,) = address(quorum)
            .call(abi.encodeCall(ApprovalQuorum.execute, (address(token), data, 1, _deadline(), sigs)));
        assertFalse(ok);
    }
}

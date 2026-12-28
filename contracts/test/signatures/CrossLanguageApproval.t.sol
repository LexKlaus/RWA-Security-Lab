// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {stdJson} from "forge-std/StdJson.sol";
import {ApprovalQuorum} from "../../src/governance/ApprovalQuorum.sol";

/// @notice Test-only stand-in for the token: records the mint the quorum makes.
contract MintRecorder {
    address public lastTo;
    uint256 public lastAmount;
    address public lastCaller;

    function mint(address to, uint256 amount) external {
        (lastTo, lastAmount, lastCaller) = (to, amount, msg.sender);
    }
}

/// @notice Module 04 - approvals produced by the Python signer service (simulated HSMs, content verification,
///         workflow) are accepted on-chain byte for byte. Fixture: `python -m app.tools.approval_fixture`.
///         Test IDs SIG-X-xx.
contract CrossLanguageApprovalTest is Test {
    using stdJson for string;

    string internal json;
    ApprovalQuorum internal quorum;
    MintRecorder internal target;
    address internal requester;

    function setUp() public {
        json = vm.readFile("test/fixtures/approval-operation.json");
        vm.chainId(json.readUint(".chainId"));
        vm.warp(json.readUint(".now"));

        address targetAddr = address(uint160(uint256(keccak256(bytes(json.readString(".targetLabel"))))));
        assertEq(targetAddr, json.readAddress(".target"), "address derivation differs between languages");
        deployCodeTo("CrossLanguageApproval.t.sol:MintRecorder", "", targetAddr);
        target = MintRecorder(targetAddr);

        requester = vm.addr(uint256(keccak256(bytes(json.readString(".requesterKeyLabel")))));
        assertEq(requester, json.readAddress(".requester"));
        address[] memory approvers = json.readAddressArray(".approvers");
        assertEq(approvers[0], vm.addr(uint256(keccak256("rwa-lab:simulated-approver-key:1"))));
        address[] memory requesters = new address[](1);
        requesters[0] = requester;
        address[] memory targets = new address[](1);
        targets[0] = targetAddr;

        address quorumAddr = address(uint160(uint256(keccak256(bytes(json.readString(".quorumLabel"))))));
        assertEq(quorumAddr, json.readAddress(".quorum"));
        deployCodeTo(
            "ApprovalQuorum.sol:ApprovalQuorum",
            abi.encode(approvers, requesters, json.readUint(".threshold"), targets),
            quorumAddr
        );
        quorum = ApprovalQuorum(quorumAddr);
    }

    /// SIG-X-01: Solidity computes the same domain separator and operation digest as Python.
    function test_SIG_X_01_DigestMatchesPython() public view {
        assertEq(quorum.domainSeparator(), json.readBytes32(".domainSeparator"));
        bytes32 digest = quorum.operationDigest(
            address(target),
            keccak256(json.readBytes(".data")),
            requester,
            json.readUint(".nonce"),
            uint64(json.readUint(".deadline"))
        );
        assertEq(digest, json.readBytes32(".digest"));
    }

    /// SIG-X-02: the Python-produced, sorted 2-of-3 bundle executes the mint.
    function test_SIG_X_02_PythonBundleExecutes() public {
        bytes[] memory sigs = abi.decode(vm.parseJson(json, ".signatures"), (bytes[]));
        vm.prank(requester);
        quorum.execute(
            address(target),
            json.readBytes(".data"),
            json.readUint(".nonce"),
            uint64(json.readUint(".deadline")),
            sigs
        );
        assertEq(target.lastTo(), json.readAddress(".investor"));
        assertEq(target.lastAmount(), json.readUint(".amount"));
        assertEq(target.lastCaller(), address(quorum));
    }

    /// SIG-X-03: the same bundle does not authorise one unit more.
    function test_SIG_X_03_PythonBundleBoundToCalldata() public {
        bytes[] memory sigs = abi.decode(vm.parseJson(json, ".signatures"), (bytes[]));
        bytes memory tampered = abi.encodeWithSignature(
            "mint(address,uint256)", json.readAddress(".investor"), json.readUint(".amount") + 1
        );
        vm.prank(requester);
        vm.expectPartialRevert(ApprovalQuorum.ApprovalQuorum__NotApprover.selector);
        quorum.execute(
            address(target), tampered, json.readUint(".nonce"), uint64(json.readUint(".deadline")), sigs
        );
    }
}

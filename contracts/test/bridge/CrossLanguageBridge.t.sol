// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {stdJson} from "forge-std/StdJson.sol";
import {BridgeEndpoint} from "../../src/bridge/BridgeEndpoint.sol";

/// @notice Test-only stand-in for the bridged token: records mints made by the endpoint.
contract BridgeMintRecorder {
    mapping(address => uint256) public minted;
    uint256 public mints;

    function mint(address to, uint256 amount) external {
        minted[to] += amount;
        ++mints;
    }

    function burn(address, uint256) external pure {}
}

/// @notice Module 08 - attestations produced by the Python attesters and relayer (finality depth, two RPC
///         sources, sorted 2-of-3) are accepted on-chain byte for byte. Fixture:
///         `python -m app.tools.bridge_fixture`. Test IDs BRG-X-xx.
contract CrossLanguageBridgeTest is Test {
    using stdJson for string;

    string internal json;
    BridgeEndpoint internal endpoint;
    BridgeMintRecorder internal token;

    function _label(string memory key) internal view returns (address) {
        return address(uint160(uint256(keccak256(bytes(json.readString(key))))));
    }

    function setUp() public {
        json = vm.readFile("test/fixtures/bridge-message.json");
        vm.chainId(json.readUint(".dstChainId"));
        token = new BridgeMintRecorder();
        address dst = _label(".dstEndpointLabel");
        assertEq(dst, json.readAddress(".dstEndpoint"), "address derivation differs between languages");
        address src = _label(".srcEndpointLabel");
        assertEq(src, json.readAddress(".srcEndpoint"));
        address[] memory attesters = json.readAddressArray(".attesters");
        assertEq(attesters[0], vm.addr(uint256(keccak256("rwa-lab:simulated-bridge-attester-key:1"))));
        deployCodeTo(
            "BridgeEndpoint.sol:BridgeEndpoint",
            abi.encode(
                makeAddr("admin"),
                makeAddr("pauser"),
                BridgeEndpoint.Mode.Burn,
                address(token),
                json.readUint(".srcChainId"),
                src,
                attesters,
                json.readUint(".threshold"),
                json.readUint(".maxPerMessage")
            ),
            dst
        );
        endpoint = BridgeEndpoint(dst);
    }

    function _message() internal view returns (BridgeEndpoint.Message memory) {
        return BridgeEndpoint.Message(
            json.readUint(".srcChainId"),
            json.readAddress(".srcEndpoint"),
            json.readUint(".dstChainId"),
            json.readAddress(".dstEndpoint"),
            uint64(json.readUint(".nonce")),
            json.readAddress(".sender"),
            json.readAddress(".recipient"),
            json.readUint(".amount")
        );
    }

    /// BRG-X-01: Solidity computes the same message id, domain separator and digest as Python.
    function test_BRG_X_01_IdAndDigestMatchPython() public view {
        BridgeEndpoint.Message memory m = _message();
        assertEq(endpoint.messageId(m), json.readBytes32(".messageId"));
        assertEq(endpoint.domainSeparator(), json.readBytes32(".domainSeparator"));
        assertEq(endpoint.attestationDigest(m), json.readBytes32(".digest"));
    }

    /// BRG-X-02: the relayer's calldata (Python-built, sorted 2-of-3 attestations) is processed and mints once.
    function test_BRG_X_02_PythonDeliveryProcessed() public {
        (bool ok,) = address(endpoint).call(json.readBytes(".calldata"));
        assertTrue(ok, "receiveMessage with Python attestations");
        assertEq(token.minted(json.readAddress(".recipient")), json.readUint(".amount"));
        assertTrue(endpoint.processed(json.readBytes32(".messageId")));
    }

    /// BRG-X-03: replaying the same Python-built delivery is rejected (CTL-19).
    function test_BRG_X_03_ReplayOfPythonDeliveryRejected() public {
        bytes memory data = json.readBytes(".calldata");
        (bool ok,) = address(endpoint).call(data);
        assertTrue(ok);
        (ok,) = address(endpoint).call(data);
        assertFalse(ok, "second delivery must revert");
        assertEq(token.mints(), 1);
    }
}

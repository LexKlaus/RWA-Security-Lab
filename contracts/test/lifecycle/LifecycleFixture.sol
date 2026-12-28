// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {GovernedFixture} from "../governance/GovernedFixture.sol";
import {NavOracle} from "../../src/oracle/NavOracle.sol";
import {LabCash} from "../../src/settlement/LabCash.sol";
import {RedemptionQueue} from "../../src/vault/RedemptionQueue.sol";
import {TreasuryVault} from "../../src/vault/TreasuryVault.sol";
import {BridgeEndpoint} from "../../src/bridge/BridgeEndpoint.sol";
import {BridgedRWAToken} from "../../src/bridge/BridgedRWAToken.sol";
import {HashTimeLockEscrow} from "../../src/bridge/HashTimeLockEscrow.sol";
import {
    LifecycleConfig,
    LifecycleA,
    LifecycleB,
    LifecycleDeployment
} from "../../script/LifecycleDeployment.sol";

/// @notice Governed Phase 3 system plus the Phase 4 contracts on both lab chains, deployed exactly as
///         script/DeployLifecycle.s.sol does. Both chains live in one EVM here: calls meant for chain B are made
///         under `vm.chainId(31338)` (`_onB`), so EIP-712 domains and the chain guard behave as on two nodes.
abstract contract LifecycleFixture is GovernedFixture {
    uint256 internal constant CHAIN_A = 31337;
    uint256 internal constant CHAIN_B = 31338;
    uint256 internal constant NAV_1 = 0.985e18; // fictional NAV per unit of face value, 18 decimals
    uint256 internal constant DAILY_CAP = 2_000_000e6;
    uint256 internal constant MAX_PER_MESSAGE = 1_000_000e6;

    // Simulated bridge attester keys, derived from public labels (lab only). Same as backend/app/services/bridge_relayer.py.
    uint256 internal attester1Pk = uint256(keccak256("rwa-lab:simulated-bridge-attester-key:1"));
    uint256 internal attester2Pk = uint256(keccak256("rwa-lab:simulated-bridge-attester-key:2"));
    uint256 internal attester3Pk = uint256(keccak256("rwa-lab:simulated-bridge-attester-key:3"));

    address internal settler = makeAddr("settler");
    address internal cashAgent = makeAddr("cashAgent");
    address internal chainBCompliance = makeAddr("chainBCompliance");

    NavOracle internal oracle;
    LabCash internal cash;
    RedemptionQueue internal queue;
    TreasuryVault internal vault;
    BridgeEndpoint internal endpointA;
    HashTimeLockEscrow internal htlcA;
    LifecycleB internal b;

    uint64 internal navRound;

    function _deployLifecycle() internal {
        _deployGoverned();
        address[] memory attesters = new address[](3);
        attesters[0] = vm.addr(attester1Pk);
        attesters[1] = vm.addr(attester2Pk);
        attesters[2] = vm.addr(attester3Pk);
        LifecycleConfig memory c = LifecycleConfig({
            deployer: address(this),
            oracleOperator: oracleOperator,
            settler: settler,
            cashAgent: cashAgent,
            pauser: pauser,
            complianceOfficer: chainBCompliance,
            attesters: attesters,
            attesterThreshold: 2,
            maxPerMessage: MAX_PER_MESSAGE,
            dailyRedemptionCap: DAILY_CAP,
            minPrice18: 0.5e18,
            maxPrice18: 1.5e18,
            maxDeviationBps: 500,
            maxStaleness: 1 days
        });
        address[] memory approvers = new address[](3);
        approvers[0] = approver1;
        approvers[1] = approver2;
        approvers[2] = approver3;
        address[] memory requesters = new address[](2);
        requesters[0] = issuer;
        requesters[1] = issuer2;

        vm.chainId(CHAIN_B);
        b = LifecycleDeployment.deployChainB(c, approvers, requesters, THRESHOLD, MIN_DELAY);
        vm.chainId(CHAIN_A);
        LifecycleA memory a =
            LifecycleDeployment.deployChainA(c, token, address(timelock), address(b.endpoint));
        vm.chainId(CHAIN_B);
        LifecycleDeployment.finishChainB(b, address(this), address(a.endpoint));
        vm.chainId(CHAIN_A);

        oracle = a.oracle;
        cash = a.cash;
        queue = a.queue;
        vault = a.vault;
        endpointA = a.endpoint;
        htlcA = a.htlc;

        // Governed step: the queue may burn what it escrows.
        (address target, bytes memory data) = LifecycleDeployment.queueBurnerGrant(token, address(queue));
        _govern(target, data, keccak256("phase4:queue-burner"));
        // Operational step: platform contracts that hold investor tokens are onboarded as platform identities.
        _onboard(address(queue), keccak256("platform:redemption-queue"));
        _onboard(address(endpointA), keccak256("platform:bridge-escrow"));
        _onboard(address(htlcA), keccak256("platform:dvp-escrow"));
    }

    // ------------------------------------------------------------------ helpers

    function _publishNav(uint256 price18) internal returns (bool) {
        navRound += 1;
        vm.prank(oracleOperator);
        return oracle.publish(navRound, price18, 18, uint64(vm.getBlockTimestamp()));
    }

    /// @dev Reserves attested, then a 2-of-3 approved mint to `to`.
    function _issue(address to, uint256 amount) internal {
        vm.warp(vm.getBlockTimestamp() + 1); // each attestation must be newer than the last
        _attest(token.totalSupply() + amount);
        _quorumExec(address(token), abi.encodeCall(token.mint, (to, amount)));
    }

    function _fundQueue(uint256 amount) internal {
        vm.prank(cashAgent);
        cash.mint(address(queue), amount);
    }

    function _request(address owner, uint256 shares) internal returns (uint256 id) {
        vm.startPrank(owner);
        token.approve(address(queue), shares);
        id = queue.requestRedeem(shares, owner);
        vm.stopPrank();
    }

    function _attesterPks(uint256 x, uint256 y) internal view returns (uint256[] memory p) {
        p = new uint256[](2);
        p[0] = x == 1 ? attester1Pk : x == 2 ? attester2Pk : attester3Pk;
        p[1] = y == 1 ? attester1Pk : y == 2 ? attester2Pk : attester3Pk;
    }

    /// @dev Attester signatures over `m` for delivery to `dst`, sorted by signer. Must be called on dst's chain.
    function _attestations(BridgeEndpoint dst, BridgeEndpoint.Message memory m, uint256[] memory pks)
        internal
        view
        returns (bytes[] memory sigs)
    {
        bytes32 digest = dst.attestationDigest(m);
        uint256[] memory sorted = _sortByAddress(pks);
        sigs = new bytes[](sorted.length);
        for (uint256 i = 0; i < sorted.length; ++i) {
            sigs[i] = _sig(sorted[i], digest);
        }
    }

    function _msgAtoB(uint64 nonce, address sender, address recipient, uint256 amount)
        internal
        view
        returns (BridgeEndpoint.Message memory)
    {
        return BridgeEndpoint.Message(
            CHAIN_A, address(endpointA), CHAIN_B, address(b.endpoint), nonce, sender, recipient, amount
        );
    }

    function _msgBtoA(uint64 nonce, address sender, address recipient, uint256 amount)
        internal
        view
        returns (BridgeEndpoint.Message memory)
    {
        return BridgeEndpoint.Message(
            CHAIN_B, address(b.endpoint), CHAIN_A, address(endpointA), nonce, sender, recipient, amount
        );
    }

    /// @dev Bridge `amount` from `who` on A to `who` on B (lock, then attested delivery on B).
    function _bridgeAtoB(address who, uint256 amount) internal returns (bytes32 id) {
        vm.chainId(CHAIN_A);
        vm.startPrank(who);
        token.approve(address(endpointA), amount);
        endpointA.send(who, amount);
        vm.stopPrank();
        BridgeEndpoint.Message memory m = _msgAtoB(endpointA.outboundNonce(), who, who, amount);
        vm.chainId(CHAIN_B);
        id = b.endpoint.receiveMessage(m, _attestations(b.endpoint, m, _attesterPks(1, 2)));
        vm.chainId(CHAIN_A);
    }

    function _allowOnB(address who) internal {
        vm.chainId(CHAIN_B);
        vm.prank(chainBCompliance);
        b.token.setAllowed(who, true);
        vm.chainId(CHAIN_A);
    }
}

// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {TimelockController} from "@openzeppelin/contracts/governance/TimelockController.sol";
import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {RWAToken} from "../src/token/RWAToken.sol";
import {ApprovalQuorum} from "../src/governance/ApprovalQuorum.sol";
import {NavOracle} from "../src/oracle/NavOracle.sol";
import {LabCash} from "../src/settlement/LabCash.sol";
import {RedemptionQueue} from "../src/vault/RedemptionQueue.sol";
import {TreasuryVault} from "../src/vault/TreasuryVault.sol";
import {BridgeEndpoint} from "../src/bridge/BridgeEndpoint.sol";
import {BridgedRWAToken} from "../src/bridge/BridgedRWAToken.sol";
import {HashTimeLockEscrow} from "../src/bridge/HashTimeLockEscrow.sol";

/// @notice Accounts and parameters for the Phase 4 contracts. See 05-access-control/role-matrix.yaml.
struct LifecycleConfig {
    address deployer; // temporary admin of chain-B contracts only; holds no role afterwards
    address oracleOperator;
    address settler; // redemption operations: prices requests at the oracle NAV, within caps
    address cashAgent; // simulated cash issuer (payment leg)
    address pauser;
    address complianceOfficer; // chain-B allow-list
    address[] attesters; // bridge attesters (simulated keys held by the Python relayer)
    uint256 attesterThreshold;
    uint256 maxPerMessage;
    uint256 dailyRedemptionCap;
    uint256 minPrice18;
    uint256 maxPrice18;
    uint16 maxDeviationBps;
    uint64 maxStaleness;
}

struct LifecycleA {
    NavOracle oracle;
    LabCash cash;
    RedemptionQueue queue;
    TreasuryVault vault;
    BridgeEndpoint endpoint;
    HashTimeLockEscrow htlc;
}

struct LifecycleB {
    TimelockController timelock;
    ApprovalQuorum quorum;
    BridgedRWAToken token;
    BridgeEndpoint endpoint;
    LabCash cash;
    HashTimeLockEscrow htlc;
}

/// @title LifecycleDeployment
/// @notice Deploys the Phase 4 contracts (Modules 06-08) on top of the governed Phase 3 system.
/// @dev    Chain A (31337): every new contract is administered by the existing TimelockController from its
///         constructor; the deployer never holds a role. Two steps cannot be done by the deployer because the
///         token and identity registry are already governed, and are therefore separate, visible actions:
///           * governance grants BURNER_ROLE on the token to the redemption queue (`queueBurnerGrant`), and
///           * the registrar onboards the platform contracts that hold investor tokens (queue, bridge escrow,
///             DvP escrow) as identities of the issuer's own platform.
///         Chain B (31338): its own quorum (same approvers) and timelock govern the bridged token and endpoint.
///         The deployer is temporary admin only until the peer endpoint on chain A is known (`finishChainB`).
library LifecycleDeployment {
    bytes32 internal constant DEFAULT_ADMIN_ROLE = 0x00;
    uint256 internal constant CHAIN_A = 31337;
    uint256 internal constant CHAIN_B = 31338;

    /// @notice Step 1 on chain B: everything except the peer link.
    function deployChainB(
        LifecycleConfig memory c,
        address[] memory approvers,
        address[] memory requesters,
        uint256 threshold,
        uint256 minDelay
    ) internal returns (LifecycleB memory b) {
        address d = c.deployer;
        (b.timelock, b.quorum) = _governanceB(d, approvers, requesters, threshold, minDelay);
        address tl = address(b.timelock);

        b.token = new BridgedRWAToken(d, c.complianceOfficer, c.pauser);
        b.endpoint = _endpoint(c, d, BridgeEndpoint.Mode.Burn, address(b.token), CHAIN_A, address(0));
        b.token.grantRole(b.token.BRIDGE_ROLE(), address(b.endpoint));
        b.token.grantRole(DEFAULT_ADMIN_ROLE, tl);
        b.token.renounceRole(DEFAULT_ADMIN_ROLE, d);

        b.cash = new LabCash(tl, c.cashAgent);
        b.htlc = new HashTimeLockEscrow();
    }

    /// @notice Step 2 on chain A: oracle, cash, redemption queue, treasury vault, bridge escrow, DvP escrow.
    function deployChainA(LifecycleConfig memory c, RWAToken token, address timelock, address peerEndpointB)
        internal
        returns (LifecycleA memory a)
    {
        a.oracle = new NavOracle(
            timelock, c.oracleOperator, c.minPrice18, c.maxPrice18, c.maxDeviationBps, c.maxStaleness
        );
        a.cash = new LabCash(timelock, c.cashAgent);
        a.queue = new RedemptionQueue(
            timelock,
            c.settler,
            token,
            IERC20(address(a.cash)),
            a.cash.decimals(),
            a.oracle,
            c.dailyRedemptionCap
        );
        a.vault = new TreasuryVault(IERC20(address(a.cash)));
        a.endpoint = _endpoint(c, timelock, BridgeEndpoint.Mode.Lock, address(token), CHAIN_B, peerEndpointB);
        a.htlc = new HashTimeLockEscrow();
    }

    function _governanceB(
        address d,
        address[] memory approvers,
        address[] memory requesters,
        uint256 threshold,
        uint256 minDelay
    ) private returns (TimelockController timelock, ApprovalQuorum quorum) {
        address[] memory executors = new address[](1);
        timelock = new TimelockController(minDelay, new address[](0), executors, d);
        address[] memory targets = new address[](1);
        targets[0] = address(timelock);
        quorum = new ApprovalQuorum(approvers, requesters, threshold, targets);
        timelock.grantRole(timelock.PROPOSER_ROLE(), address(quorum));
        timelock.grantRole(timelock.CANCELLER_ROLE(), address(quorum));
        timelock.renounceRole(DEFAULT_ADMIN_ROLE, d);
    }

    function _endpoint(
        LifecycleConfig memory c,
        address admin,
        BridgeEndpoint.Mode mode,
        address token,
        uint256 peerChainId,
        address peer
    ) private returns (BridgeEndpoint) {
        return new BridgeEndpoint(
            admin, c.pauser, mode, token, peerChainId, peer, c.attesters, c.attesterThreshold, c.maxPerMessage
        );
    }

    /// @notice Step 3 on chain B: link to chain A's endpoint and hand the endpoint to chain B's timelock.
    function finishChainB(LifecycleB memory b, address deployer, address peerEndpointA) internal {
        b.endpoint.setPeer(peerEndpointA);
        b.endpoint.grantRole(DEFAULT_ADMIN_ROLE, address(b.timelock));
        b.endpoint.renounceRole(DEFAULT_ADMIN_ROLE, deployer);
    }

    /// @notice The governed call that lets the queue burn the tokens it escrows (scheduled via quorum + timelock).
    function queueBurnerGrant(RWAToken token, address queue)
        internal
        view
        returns (address target, bytes memory data)
    {
        return (
            address(token), abi.encodeWithSignature("grantRole(bytes32,address)", token.BURNER_ROLE(), queue)
        );
    }
}

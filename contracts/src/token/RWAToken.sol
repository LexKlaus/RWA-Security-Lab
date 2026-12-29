// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import {SeparationOfDuties} from "../governance/SeparationOfDuties.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {LabNetworkGuard} from "../LabNetworkGuard.sol";
import {IdentityRegistry} from "../identity/IdentityRegistry.sol";
import {Compliance} from "../identity/Compliance.sol";
import {ReserveVerification} from "../reserves/ReserveVerification.sol";

/// @title RWAToken
/// @notice Permissioned token representing units of a SIMULATED government bond programme. Holding it confers no
///         legal ownership: the off-chain register is the register of record (CTL-34, CTL-42, ADR-0009).
/// @dev    Controls (Modules 02 and 03):
///         * CTL-11 every mint asks ReserveVerification whether fresh attested reserves cover the new supply.
///         * CTL-09 every balance change goes through `_update`, which OpenZeppelin v5 calls for mint, burn,
///           transfer and transferFrom alike; there is no second path to forget.
///         * CTL-37 (partial) lost-wallet recovery: compliance proposes, a separate recovery agent executes after
///           a fixed delay, only to a verified wallet of the same identity, with events. Governance timelock and
///           M-of-N approval are added in Phase 3.
///         Controls (Module 05):
///         * CTL-02 conflicting roles cannot be held by one account (`_conflictingRolePairs`).
///         * CTL-07 the pauser can pause; only DEFAULT_ADMIN (the governance timelock in a governed deployment)
///           can unpause.
///         * CTL-41 issuance and redemption emit `Issued` / `Redeemed` naming the acting account, in addition to
///           the ERC-20 `Transfer`, so a monitor can attribute every supply change.
///         In the governed deployment (script/DeployGoverned.s.sol) DEFAULT_ADMIN_ROLE and RECOVERY_AGENT_ROLE are
///         held by the TimelockController, so recovery execution needs M-of-N approval plus the timelock delay.
///         One token unit = one unit of face value of the fictional currency, 6 decimals.
///         Educational code: not audited, holds no real value.
contract RWAToken is ERC20, SeparationOfDuties, Pausable, LabNetworkGuard {
    bytes32 public constant MINTER_ROLE = keccak256("MINTER_ROLE");
    bytes32 public constant BURNER_ROLE = keccak256("BURNER_ROLE");
    bytes32 public constant PAUSER_ROLE = keccak256("PAUSER_ROLE");
    bytes32 public constant COMPLIANCE_ROLE = keccak256("COMPLIANCE_ROLE");
    bytes32 public constant RECOVERY_AGENT_ROLE = keccak256("RECOVERY_AGENT_ROLE");

    uint64 public constant RECOVERY_DELAY = 2 days;
    string public constant NOTICE =
        "SIMULATED lab token. Represents a fictional claim; the off-chain register is the register of record.";

    struct Recovery {
        address lostWallet;
        address newWallet;
        uint64 eta;
        bool done;
        bool cancelled;
    }

    IdentityRegistry public immutable identityRegistry;
    Compliance public immutable compliance;
    ReserveVerification public immutable reserves;

    mapping(address wallet => bool) public frozen;
    mapping(uint256 id => Recovery) private _recoveries;
    uint256 public recoveryCount;
    /// @dev Set only inside executeRecovery so that `_update` skips sender-side checks for the lost wallet.
    bool private _inRecovery;

    event Issued(address indexed to, uint256 amount, address indexed by);
    event Redeemed(address indexed from, uint256 amount, address indexed by);
    event WalletFrozen(address indexed wallet, bool frozen, address indexed by);
    event RecoveryProposed(
        uint256 indexed id, address indexed lostWallet, address indexed newWallet, uint64 eta
    );
    event RecoveryCancelled(uint256 indexed id, address indexed by);
    event RecoveryExecuted(
        uint256 indexed id, address indexed lostWallet, address indexed newWallet, uint256 amount
    );

    error RWAToken__ZeroAddress();
    error RWAToken__WalletFrozen(address wallet);
    error RWAToken__TransferNotCompliant(uint8 reason);
    error RWAToken__RecoveryUnknown(uint256 id);
    error RWAToken__RecoveryClosed(uint256 id);
    error RWAToken__RecoveryNotReady(uint256 id, uint64 eta);
    error RWAToken__RecoveryIdentityMismatch(address lostWallet, address newWallet);

    constructor(
        string memory name_,
        string memory symbol_,
        address admin,
        IdentityRegistry registry,
        Compliance compliance_,
        ReserveVerification reserves_
    ) ERC20(name_, symbol_) {
        if (
            admin == address(0) || address(registry) == address(0) || address(compliance_) == address(0)
                || address(reserves_) == address(0)
        ) revert RWAToken__ZeroAddress();
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        identityRegistry = registry;
        compliance = compliance_;
        reserves = reserves_;
    }

    function decimals() public pure override returns (uint8) {
        return 6;
    }

    // ------------------------------------------------------------------ issuance and redemption

    /// @notice Issue tokens to a verified investor, only if fresh attested reserves cover the resulting supply.
    function mint(address to, uint256 amount) external onlyRole(MINTER_ROLE) {
        reserves.requireBacked(totalSupply() + amount);
        _mint(to, amount);
        emit Issued(to, amount, msg.sender);
    }

    /// @notice Redemption burn by the issuer's burner (after off-chain settlement). Works on ineligible holders,
    ///         so an investor whose claim expired can still be redeemed out.
    function burn(address from, uint256 amount) external onlyRole(BURNER_ROLE) {
        _burn(from, amount);
        emit Redeemed(from, amount, msg.sender);
    }

    // ------------------------------------------------------------------ compliance actions

    function setFrozen(address wallet, bool isFrozen) external onlyRole(COMPLIANCE_ROLE) {
        frozen[wallet] = isFrozen;
        emit WalletFrozen(wallet, isFrozen, msg.sender);
    }

    function pause() external onlyRole(PAUSER_ROLE) {
        _pause();
    }

    function unpause() external onlyRole(DEFAULT_ADMIN_ROLE) {
        _unpause();
    }

    // ------------------------------------------------------------------ governed recovery (CTL-37, partial)

    function proposeRecovery(address lostWallet, address newWallet)
        external
        onlyRole(COMPLIANCE_ROLE)
        returns (uint256 id)
    {
        if (lostWallet == address(0) || newWallet == address(0)) {
            revert RWAToken__ZeroAddress();
        }
        _requireSameIdentity(lostWallet, newWallet);
        id = ++recoveryCount;
        // uint64 seconds overflow in ~584 billion years.
        // forge-lint: disable-next-line(unsafe-typecast)
        uint64 eta = uint64(block.timestamp) + RECOVERY_DELAY;
        _recoveries[id] =
            Recovery({lostWallet: lostWallet, newWallet: newWallet, eta: eta, done: false, cancelled: false});
        emit RecoveryProposed(id, lostWallet, newWallet, eta);
    }

    function cancelRecovery(uint256 id) external onlyRole(COMPLIANCE_ROLE) {
        Recovery storage r = _openRecovery(id);
        r.cancelled = true;
        emit RecoveryCancelled(id, msg.sender);
    }

    /// @notice Move the whole balance of the lost wallet to the new one and freeze the lost wallet.
    function executeRecovery(uint256 id) external onlyRole(RECOVERY_AGENT_ROLE) {
        Recovery storage r = _openRecovery(id);
        if (block.timestamp < r.eta) revert RWAToken__RecoveryNotReady(id, r.eta);
        _requireSameIdentity(r.lostWallet, r.newWallet);
        r.done = true;
        uint256 amount = balanceOf(r.lostWallet);
        _inRecovery = true;
        _transfer(r.lostWallet, r.newWallet, amount);
        _inRecovery = false;
        frozen[r.lostWallet] = true;
        emit WalletFrozen(r.lostWallet, true, msg.sender);
        emit RecoveryExecuted(id, r.lostWallet, r.newWallet, amount);
    }

    function getRecovery(uint256 id) external view returns (Recovery memory) {
        return _recoveries[id];
    }

    function _openRecovery(uint256 id) private view returns (Recovery storage r) {
        r = _recoveries[id];
        if (r.lostWallet == address(0)) revert RWAToken__RecoveryUnknown(id);
        if (r.done || r.cancelled) revert RWAToken__RecoveryClosed(id);
    }

    function _requireSameIdentity(address lostWallet, address newWallet) private view {
        bytes32 ref = identityRegistry.identityOf(lostWallet);
        if (ref == bytes32(0) || lostWallet == newWallet || identityRegistry.identityOf(newWallet) != ref) {
            revert RWAToken__RecoveryIdentityMismatch(lostWallet, newWallet);
        }
    }

    // ------------------------------------------------------------------ separation of duties (CTL-02)

    /// @dev Administrator vs every operational role; minter vs burner, compliance and recovery (one key must not
    ///      create supply and also remove or move it); compliance (proposes recovery) vs recovery agent (executes).
    function _conflictingRolePairs() internal pure override returns (bytes32[2][] memory p) {
        p = new bytes32[2][](8);
        p[0] = [DEFAULT_ADMIN_ROLE, MINTER_ROLE];
        p[1] = [DEFAULT_ADMIN_ROLE, BURNER_ROLE];
        p[2] = [DEFAULT_ADMIN_ROLE, PAUSER_ROLE];
        p[3] = [DEFAULT_ADMIN_ROLE, COMPLIANCE_ROLE];
        p[4] = [MINTER_ROLE, BURNER_ROLE];
        p[5] = [MINTER_ROLE, COMPLIANCE_ROLE];
        p[6] = [MINTER_ROLE, RECOVERY_AGENT_ROLE];
        p[7] = [COMPLIANCE_ROLE, RECOVERY_AGENT_ROLE];
    }

    // ------------------------------------------------------------------ holdings per identity (CTL-09)

    /// @notice Total units held by all wallets currently linked to an identity.
    function identityBalanceOf(bytes32 identityRef) public view returns (uint256 total) {
        address[] memory linked = identityRegistry.walletsOf(identityRef);
        for (uint256 i; i < linked.length; ++i) {
            total += balanceOf(linked[i]);
        }
    }

    /// @dev Moves between two wallets of the same identity (including recovery) do not change its total.
    function _identityBalanceAfter(address from, address to, uint256 value) private view returns (uint256) {
        bytes32 ref = identityRegistry.identityOf(to);
        if (ref == bytes32(0)) return value; // unregistered receiver: Compliance refuses it anyway
        uint256 current = identityBalanceOf(ref);
        return from != address(0) && identityRegistry.identityOf(from) == ref ? current : current + value;
    }

    // ------------------------------------------------------------------ the single balance-change hook (CTL-09)

    function _update(address from, address to, uint256 value) internal override whenNotPaused {
        bool recovery = _inRecovery;
        if (!recovery) {
            if (from != address(0) && frozen[from]) revert RWAToken__WalletFrozen(from);
            if (to != address(0) && frozen[to]) revert RWAToken__WalletFrozen(to);
        } else if (frozen[to]) {
            revert RWAToken__WalletFrozen(to);
        }
        if (to != address(0)) {
            (bool ok, uint8 reason) = compliance.check(
                recovery ? address(0) : from,
                to,
                value,
                balanceOf(to) + value,
                _identityBalanceAfter(from, to, value)
            );
            if (!ok) revert RWAToken__TransferNotCompliant(reason);
        }
        super._update(from, to, value);
    }
}

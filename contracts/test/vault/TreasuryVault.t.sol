// SPDX-License-Identifier: MIT
pragma solidity 0.8.39;

import {Test} from "forge-std/Test.sol";
import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {LabCash} from "../../src/settlement/LabCash.sol";
import {TreasuryVault} from "../../src/vault/TreasuryVault.sol";
import {NaiveShareVault} from "./NaiveShareVault.sol";

/// @notice Module 07 - ERC-4626 accounting and the first-depositor inflation attack (TM-027, CTL-18).
///         Test IDs VLT-SC-xx.
contract TreasuryVaultTest is Test {
    event AttackResult(uint256 attackerOut, uint256 victimOut);

    LabCash internal cash;
    TreasuryVault internal vault;
    NaiveShareVault internal naive;
    address internal agent = makeAddr("cashAgent");
    address internal attacker = makeAddr("attacker");
    address internal victim = makeAddr("victim");

    uint256 internal constant VICTIM_DEPOSIT = 1_000_000e6;
    uint256 internal constant DONATION = 1_000_000e6;

    function setUp() public {
        vm.chainId(31337);
        cash = new LabCash(address(this), agent);
        vault = new TreasuryVault(IERC20(address(cash)));
        naive = new NaiveShareVault(IERC20(address(cash)));
        vm.startPrank(agent);
        cash.mint(attacker, DONATION + 1);
        cash.mint(victim, VICTIM_DEPOSIT);
        vm.stopPrank();
    }

    /// @dev Attacker deposits 1 unit, donates 1m directly, victim's 1m deposit mints 0 shares, attacker takes all.
    function test_VLT_SC_01_InflationAttackSucceedsOnNaiveVault() public {
        vm.startPrank(attacker);
        cash.approve(address(naive), 1);
        naive.deposit(1, attacker);
        cash.transfer(address(naive), DONATION);
        vm.stopPrank();

        vm.startPrank(victim);
        cash.approve(address(naive), VICTIM_DEPOSIT);
        uint256 victimShares = naive.deposit(VICTIM_DEPOSIT, victim);
        vm.stopPrank();
        assertEq(victimShares, 0, "victim's deposit bought zero shares");

        vm.prank(attacker);
        naive.redeem(1, attacker);
        assertEq(
            cash.balanceOf(attacker), DONATION + 1 + VICTIM_DEPOSIT, "attacker took the victim's deposit"
        );
    }

    function test_VLT_SC_02_SameAttackFailsOnTreasuryVault() public {
        vm.startPrank(attacker);
        cash.approve(address(vault), 1);
        vault.deposit(1, attacker);
        cash.transfer(address(vault), DONATION);
        vm.stopPrank();

        vm.startPrank(victim);
        cash.approve(address(vault), VICTIM_DEPOSIT);
        uint256 victimShares = vault.deposit(VICTIM_DEPOSIT, victim);
        vm.stopPrank();
        assertGt(victimShares, 0);

        uint256 attackerShares = vault.balanceOf(attacker);
        vm.prank(attacker);
        uint256 attackerOut = vault.redeem(attackerShares, attacker, attacker);
        vm.prank(victim);
        uint256 victimOut = vault.redeem(victimShares, victim, victim);
        // The victim keeps almost all of their deposit. The attacker gets back only about half of the donation:
        // the other half accrues to the virtual shares, so the attack is a large loss instead of a profit.
        assertLt(attackerOut, (DONATION + 1) * 51 / 100, "attacker loses about half of what it donated");
        assertGt(victimOut, VICTIM_DEPOSIT * 999 / 1000, "victim keeps more than 99.9%");
        emit AttackResult(attackerOut, victimOut);
    }

    function test_VLT_SC_03_RoundingFavoursTheVault() public {
        vm.startPrank(victim);
        cash.approve(address(vault), VICTIM_DEPOSIT);
        vault.deposit(VICTIM_DEPOSIT, victim);
        vm.stopPrank();
        vm.prank(agent);
        cash.mint(address(vault), 333_333); // yield so that the share price is not round
        uint256 assets = 1_000_001;
        uint256 sharesForDeposit = vault.previewDeposit(assets);
        uint256 sharesForWithdraw = vault.previewWithdraw(assets);
        assertGe(
            sharesForWithdraw,
            sharesForDeposit,
            "withdrawing costs at least as many shares as depositing gives"
        );
        uint256 shares = 1_000_000;
        assertGe(
            vault.previewMint(shares),
            vault.previewRedeem(shares),
            "minting costs at least what redeeming pays"
        );
    }

    function testFuzz_VLT_SC_F1_DepositThenRedeemNeverProfits(uint256 amount, uint256 donation) public {
        amount = bound(amount, 1, VICTIM_DEPOSIT);
        donation = bound(donation, 0, DONATION);
        vm.prank(attacker);
        cash.transfer(address(vault), donation);
        vm.startPrank(victim);
        cash.approve(address(vault), amount);
        uint256 shares = vault.deposit(amount, victim);
        uint256 out = vault.redeem(shares, victim, victim);
        vm.stopPrank();
        assertLe(out, amount, "a round trip never returns more than was deposited");
    }

    function test_VLT_SC_04_DecimalsOffsetIsSix() public view {
        assertEq(vault.decimals(), 12, "6 asset decimals + 6 offset");
        assertEq(vault.asset(), address(cash));
    }
}

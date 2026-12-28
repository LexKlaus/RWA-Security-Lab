# ADR-0015 Asynchronous redemption queue and a separate ERC-4626 liquidity vault

- Status: Accepted (2026-12-28, Phase 4)

**Context.** TM-026..TM-029. Redemptions of a bond fund settle against available cash at the published NAV, often
with caps. ERC-4626 vaults are synchronous; ERC-7540 adds request/claim flows. The ROADMAP diagram shows the
redemption approval as M-of-N.

**Decision.**

1. `RedemptionQueue` models the ERC-7540 request -> claimable -> claim pattern (concept only, not the interface):
   unique sequential ids, tokens escrowed at request, payout fixed at approval from `NavOracle.tryPrice` with
   `Decimals.valueAt` rounding **down**, cash reserved at approval, escrowed tokens burned at approval
   (`BURNER_ROLE` granted to the queue by governance), cash paid once at claim. Cancel and reject return tokens.
2. Approval is an **operations** role (`SETTLER_ROLE`), not M-of-N. The settler cannot choose price or amount;
   both come from the request and the oracle, and a daily cash cap and available liquidity bound every approval.
   Changing the cap is governed (quorum + timelock). This deviates from the ARCHITECTURE diagram on purpose:
   M-of-N per redemption adds delay without adding control over a value the settler cannot set.
3. `TreasuryVault` is a separate OpenZeppelin ERC-4626 vault over simulated cash with a decimals offset of 6, used
   to demonstrate the donation/inflation attack and its mitigation (VLT-SC-01..04). It is not on the redemption
   path.

**Consequences.** Double settlement is prevented by the state machine and checked by invariants, Echidna and an
off-chain ledger rebuilt from events. A compromised settler can approve pending requests early or reject them
(availability and fairness), not mint value. The vault mitigation reduces, not removes, donation effects: the
attacker in VLT-SC-02 loses about half of the donation and the victim is not diluted.

# Design: #11153

## Decisions
- **One alert for both Sonnet models.** The limit is a limit of the Claude spend of a day, so two rules would let 30 USD pass.

## Rejected alternatives
- Plans with Sonnet 5.6 in the same change: a plan costs about 2 to 3 USD, so the stage job costs 30 USD a day or more, and no comparison shows better plans.
- A higher threshold of `ClaudeSpendDailyHigh`: only the owner sets the spend limit.

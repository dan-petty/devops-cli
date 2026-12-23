# Design: #11153

## Decisions
- **Window of 200,000 tokens.** The group allows 1,000,000. The agent clears old tool results at 70% of the window, and each request pays for its history, so the window limits the cost of a long run.
- **Effort `medium`, named in the config.** It is the default of Sonnet 5.6, but the default of Sonnet 5.5 was `high`. A named value does not change with the model.
- **One alert for both Sonnet models.** The limit is a limit of the Claude spend of a day, so two rules would let 30 USD pass.

## Rejected alternatives
- An effort in the config of the Kilo engine: it changes no request result today, because the default is the same value.
- A higher threshold of `ClaudeSpendDailyHigh`: only the owner sets the spend limit.
- The name `claude-sonnet-5-6` with no prefix: both names get the same request profile (#7910), and the owner named the one with the prefix.

# Design

## Decisions

- Collect matching open Items (`state is GitHubState.OPEN`, `status is None`, `owner is None`) in `plan_intake` (`IntakePlan.reopened`) so `_run_intake_adapter` reuses the existing issue read without extra store queries.
- Apply `write_status(store, item, StatusFacts(needs_refine=True))` inside `_run_intake_adapter` on every round (label condition, so lost webhook deliveries and pre-release reopens recover) and inside `_intake_one` when `delivery.action == "reopened"`.
- Keep `apply_intake` and `("issues", "edited")` scoped handling unchanged so editing an existing Item stays a no-op (`roadmap-scoped-updates`) and unit tests calling `plan_intake`+`apply_intake` directly are unaffected.

## Rejected alternatives

- Deriving `Planned` instead of `New`: rejected because a reopened issue typically indicates a reverted or incomplete delivery that refine must inspect first.
- Gating on the reopen event alone: rejected because pre-release reopens and lost webhook deliveries lack an event.

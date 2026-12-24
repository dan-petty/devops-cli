# Design

## Decisions
- **One cap for the structured tasks.** `DEFAULT_AI_REVIEW_MAX_TOKENS` is the default of the review tasks, and the ConfigMaps give the same value to the refine tasks. A test compares them.
- **The new run is in `run_structured_output`.** Refine, consolidate and review all use it, so one place has the rule. The new run sends the same messages, because the fault is random and is not in the messages.
- **Two runs at most.** A third run removes few failures and adds the cost of 64,000 tokens.

## Rejected alternatives
- **Set reasoning to off.** Rejected: 0 of 6 replies ran to the cap, but the answers were much shorter for 2 of the 3 items.
- **Use a lower `reasoning_effort`.** Rejected: the tasks set `medium` now, and the model does not obey it.
- **Select a different provider.** Rejected: the gateway sets the providers for each request, and one provider serves almost all calls.
- **Use a cap of 48,000 tokens.** Rejected: it cuts good replies.

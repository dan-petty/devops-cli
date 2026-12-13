# Design

## Decisions
- **One tally, the one of refine.** The agent runs wrap their model requests in `attempt_context()`. The spend ledger already calls `record_attempt_ai` for each request, so the context holds the cost, the served model, the route and the input token samples with the names that refine uses. No second counter and no price table in the job code.
- **Implement keeps its own conversation tally.** `_Conversation` already keeps a private `AttemptContext` for the model and token fields. Only the cost needs the ledger, so `run_agent` reads `cost_usd_micros` from the new context and does not replace the private one. The change stays small and the existing fields do not move.
- **Stage carries the usage in the outcome file.** The agent container and the `publish` container are two processes. `StageOutcome` gets optional fields, and `publish` copies them to `StageAttempt`. An outcome with no field (older file, kilo engine, setup end) gives an attempt with none, and `counts()` and `names()` leave them out.
- **No invented zero.** The usage is set only when the context counted a request (`model_calls > 0`). A run that sent no request keeps `None`. A counted request that the ledger priced at 0 (a local model) writes `cost_usd_micros=0`, as refine does.
- **No new query.** The Loki rules and the grade queries read each field with its own regular expression (`|~ " cost_usd_micros=[0-9]+ "`), so no query changes.

## Rejected alternatives
- Sum the cost from the ledger database after the Job. The runner pod and the Service do not share the ledger, and a second read path would repeat `record_attempt_ai`.
- Compute the cost in `publish` from the token sums of the outcome. It would need the price of the served model there, which only the ledger knows.
- Replace the private tally of `_Conversation` by the new context. It would remove a few lines but change the path of the existing model fields, with no gain for this issue.

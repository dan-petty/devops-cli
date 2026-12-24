# Design

## Decisions
- **`CutReplyRetry` is a small pydantic-ai capability.** It raises `RetryModelRequest` in its after hook, which the library documents for this use. The runs of `investigate` stream only to keep the connection open, and `drain_events` reads each stream to its end, so a second attempt is safe there.
- **A reply that holds a complete answer stays.** A reply can hold valid JSON or complete tool calls and end with the finish reason `length`. The library accepts such a reply, and a new reply can be worse.
- **The spend hook is inside the retry.** The retry raises in its after hook, so a hook outside it does not see the cut reply. The first test showed no spend record for that reply.
- **The cap is in the ConfigMaps.** A default in the code replaces the `ai.max_tokens` of each user, also for a model with a smaller limit.
- **Two attempts at most.** A third attempt removes few failures and adds the cost of 64,000 tokens. Two replies of 64,000 tokens take about as long as one reply at the old limit.
- **The checks before a step stay as they are.** The spend cap and the deadline of a run look at each step and not at each attempt, so a run can go over them by one reply. The `token_budget` of a review counts the replies that break the schema, and not a cut reply.

## Rejected alternatives
- **Use `RetryOnModelErrors` of pydantic-ai.** Rejected: it judges no streamed reply, and it asks again for a complete reply that ends with `length`. It also sets `max_retries` to 0, so an Ollama model gets no retry of a 503. The capability has about 30 lines in its place.
- **Start the run again in `run_structured_output`.** Rejected: the library has this function, and a new run loses the tool results of an investigation.
- **Set reasoning to off.** Rejected: 0 of 6 replies ran to the cap, but the answers were much shorter for 2 of the 3 items.
- **Use a lower `reasoning_effort`.** Rejected: the tasks set `medium` now, and the model does not obey it.
- **Select a different provider.** Rejected: the gateway sets the providers for each request, and one provider serves almost all calls.
- **Use a cap of 96,000 tokens.** Rejected: it cuts no good reply of the measured days, but a reply with no end costs 50% more.

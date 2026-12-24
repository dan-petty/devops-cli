# Design

## Decisions
- **`CutReplyRetry` is a subclass of `RetryOnModelErrors`.** The capability does not judge a streamed reply, because the consumer has the reply by then. The runs of `investigate` stream only to keep the connection open, and `drain_events` reads each stream to its end, so a second attempt is safe there. The subclass changes only this one condition.
- **The spend hook is inside the retry.** The retry raises in its after hook, so a hook outside it does not see the cut reply. The first test showed no spend record for that reply.
- **The cap is in the ConfigMaps.** A default in the code replaces the `ai.max_tokens` of each user, also for a model with a smaller limit.
- **Two attempts at most.** A third attempt removes few failures and adds the cost of 64,000 tokens. The attempts share the request timeout, so a job does not become longer than its timeout permits.

## Rejected alternatives
- **Start the run again in `run_structured_output`.** Rejected: the library has this function, and a new run loses the tool results of an investigation.
- **Set reasoning to off.** Rejected: 0 of 6 replies ran to the cap, but the answers were much shorter for 2 of the 3 items.
- **Use a lower `reasoning_effort`.** Rejected: the tasks set `medium` now, and the model does not obey it.
- **Select a different provider.** Rejected: the gateway sets the providers for each request, and one provider serves almost all calls.
- **Use a cap of 96,000 tokens.** Rejected: it cuts no good reply of the measured days, but a reply with no end costs 50% more.

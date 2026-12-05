# Design

## Decisions

- **One request in each call.** Each caller sends one request, so the list parameter, the gather and the cap of 8 have no use. `decide` and `adecide` take one `DecisionRequest`. A future caller with many requests calls `adecide` in its own `TaskGroup`, with its own bound.
- **No wrapper for the timeout.** `RunTimedOut` is a `TimeoutError`. The two `except RunTimedOut` blocks only changed the type, and every consumer tests `TimeoutError`. The log line names the real class.
- **`decide` keeps `managed_thread_event_loop()`.** It closes the loop that pydantic-ai opens for `Agent.run_sync`. Without it, a later garbage collection reports an unclosed loop and the tests, which turn warnings into errors, fail.
- **The module functions share names with the chain methods.** `decide` and `adecide` in `decision_step.py` and `ResolverChain.decide` and `ResolverChain.adecide` do not clash, because a method is an attribute of its class.

## Rejected alternatives

- **A `TaskGroup` for many requests.** No caller sends more than one, so it would add a batch layer with no user.
- **Drop `managed_thread_event_loop()` so that three calls share one loop.** The loop leaks after each call, and the warnings check fails.
- **Add `RunTimedOut` to `FAILED` and `CLASS_BY_ERROR`.** `TimeoutError` already matches it. A second entry would hide that fact.

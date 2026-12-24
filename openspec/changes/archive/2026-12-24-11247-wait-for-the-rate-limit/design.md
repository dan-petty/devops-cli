# Design: #11247 and #11240

## Decisions
- **`RateLimitWait` is a second `RetryOnModelErrors`, beside `GatewayRetryCapability`.** The first capability sends a call again with no wait, at most `ai.max_retries` times, and the cluster sets this count to 1. A rate limit needs a wait and more attempts, so it has its own count.
- **Five attempts.** The largest burst that was measured is 329 embedding batches of one refine job (#11229). At 120 requests each minute, it fills 3 windows in sequence. Four waits of 60 s pass these windows.
- **With no `retry-after`, the wait is 60 s to 120 s.** The library takes off up to a half of its backoff. A backoff of 2 windows thus gives a wait of at least 1 window.
- **The deadline of the call covers the waits.** The library starts no wait that ends after `request_timeout`. The run then gets the HTTP 429 at once.
- **The time limit of a caller is the deadline of the call.** `chat_structured` sets `request_timeout` to its parameter `timeout`. Two callers give this parameter, the intake proposal (45 s) and the consolidate judge (at most 300 s), and each takes it from the time budget of its run. The narrative of the project review calls its agent directly with a limit of 60 s, so it sets `request_timeout` itself. `timeout` alone limits only one send, so the waits went past the three limits. `ai.timeout` stays a limit for the next data of a reply and sets no deadline.
- **An HTTP 429 of a provider gets the same wait.** The router retried that call, but the status is the same and the provider also asks for a wait. An error frame with code 429 in an open stream keeps the rule of the other frames.
- **`fail_timed_out_calls` changes only a `TimeoutError` of the file and shell tools of `Coder`.** The harness gives each `WorkspaceError` to the model as a failed call, except `WorkspaceUnavailableError`, which ends the run. The hook gives a failed call for the one error that the harness does not know. A failed call uses the request limit, the tool call limit and the time of the run, so a workspace that never answers still ends the run.
- **The callers of the agent catch `WorkspaceError` and `OSError`.** These errors are not `AgentRunError`, so they went through both callers. `_Conversation.turn` gives the class `ci_infra` directly, because it knows the cause. The rules of `classify_failure` read the text `Resource temporarily unavailable` of a refused process start as `provider`. `run_stage_agent` ends as `ci_infra`, or as `setup` before the agent is ready, and writes the text of the error to the log.

## Rejected alternatives
- **Raise `ai.max_retries`.** Rejected: `GatewayRetryCapability` has an `initial_delay` of 0 and does not match an answered status, so more attempts add no wait.
- **Set `num_retries` in the gateway.** Rejected: the rate limiter is a hook that runs before the router (`parallel_request_limiter_v3.py`), so no router setting applies to its refusal.
- **Add a transport retry with `create_async_retry_transport`.** Rejected: the deadline of the call does not cover it, and a second retry layer breaks rule CL2 of `docs/SERVICE_PATTERNS.md`.
- **Keep a request budget for embedding calls in the client.** Rejected: `default_api_key_rpm_limit` of LiteLLM does this for all jobs of the key, and a client knows only its own calls.
- **Start the agent run again after a `TimeoutError`.** Rejected: a new run loses the edits and the context of the run.
- **Give each `OSError` of a tool to the model.** Rejected: an error such as `Too many open files` does not go away, and the model cannot correct it.

## Risks
- A 429 that comes after a failed connect uses the attempt count that the two capabilities share for one step. With `ai.max_retries` 1, a connect that fails after a wait ends the run.
- `_SPAWN_GRACE` is a private name of pydantic-ai. The tests set it to 0 s to get the real error, so an update that renames it fails these tests.

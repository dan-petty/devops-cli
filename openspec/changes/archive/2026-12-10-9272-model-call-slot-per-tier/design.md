# Design

## Context

The roadmap Service runs each row of its due table in a lane, a worker thread. Each lane runs
`agent.run_sync` of pydantic-ai on its own thread with no running event loop
(`_guard_sync_event_loop`, `structured.py:80-86`). Thus the slot that all lanes share is a
blocking `threading.Semaphore`.
`network.model_call_slot` is the one place that takes it. `chat_structured` and the dispatch path
of `unified.py` are its callers.

## Decisions

1. **The structured call takes its slot before the model run.** `chat_structured` holds
   `network.model_call_slot(model_name)` around `run_structured_output`, inside its
   `ai.client.chat_structured` span and after its cache read. The `invoke_agent` and `chat` spans of
   the run then start after the wait, and one slot covers every request of the run, output retries
   included. A cache hit takes no slot.
2. **One slot pool for each tier.** `model_call_tier(model)` returns `local` when
   `pricing.is_local_tier` accepts the model name, else `hosted`. That function is the project's
   one definition of the local tier: `local/` groups, the gateway groups that a local deployment
   answers, and Ollama names. `set_model_call_limit(local, hosted, *, timeout_seconds)` makes one
   `threading.Semaphore` for each tier. The local tier keeps 1 slot (#2564).
3. **The telemetry is in the slot.** `_wait_for_model_call_slot` copies `_wait_for_gateway_slot`:
   an `ai.llm.model_call_slot` span, one observation of
   `devops_cli_ai_model_call_slot_wait_seconds` with `tier` and `outcome`, and
   `AIClientError` past the timeout. Both callers get it with no code of their own.
4. **The gauge counts waiting calls by tier.** A lock guards a count for each tier. The count goes
   up before `acquire` and down after it, in a `finally`, and each change records
   `devops_cli_ai_model_call_slot_waiting` with the new count. A timeout also takes the count down.
5. **Settings.** `service.model_call_concurrency` keeps its name and is the local limit (default
   1). The live ConfigMaps `devops-cli-config` and `devops-cli-config-overrides` do not set it, so
   no live value changes meaning. `service.model_call_concurrency_hosted` defaults to 4: five
   structured calls started within 72 s on 2026-12-09. `service.model_call_slot_timeout_seconds`
   defaults to 1800: the longest wait seen was 1,438 s.

## Rejected alternatives

- **Keep the per-request hook and add the telemetry to it (option B of the issue).** In
  pydantic-ai-slim 2.80.0, `Instrumentation` is outermost
  (`pydantic_ai/capabilities/instrumentation.py:248-249`) and opens the `chat` span in
  `wrap_model_request` (line 509). The wait stays in the `chat` span. With the hook in place, the
  new test finds the `ai.llm.model_call_slot` span under the `chat` span and fails.
- **Raise `service.model_call_concurrency` only (option D of the issue).** A higher shared limit
  also lets local-tier calls overlap, which #2564 prevents: the local model host serves one call at
  a time.
- **A second `local/` prefix check in `network.py`.** `pricing._is_local_tier` (`pricing.py:253`)
  already holds the local tier, with the local gateway groups and Ollama names, and
  `job_grade_report.py:50` imports it. A second check would drift from it.
- **`anyio.CapacityLimiter`.** The alternatives check of the issue named it. It limits async tasks
  in one event loop, and the lanes of the Service are threads that each run `run_sync` with no
  shared loop.
- **A hosted limit of 2.** Two slots leave most of a burst of 5 structured calls waiting.

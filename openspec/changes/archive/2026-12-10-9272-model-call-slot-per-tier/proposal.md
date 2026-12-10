# Proposal: #9272

## Why

The roadmap Service lets only one structured model call run at a time, and one slot serves all
model tiers (#9272). A call that cannot take the slot waits in the process, and no span, metric or
timeout records the wait. Since #9067, `chat_structured` holds the slot in a pydantic-ai
`Hooks(model_request=...)` hook. The `Instrumentation` capability of pydantic-ai 2.80.0 is
outermost and opens the `chat` span in its `wrap_model_request`, so the wait is inside the `chat`
and `invoke_agent` spans. Thus a call that waits looks like a slow model. On 2026-12-09 a Tempo
search found 2.27 h of slot wait in 38 structured `chat` spans, with a longest wait of 1,438 s. A
local-tier call of 20 s waited 1,357 s behind hosted-tier calls.

## What Changes

- `chat_structured` takes its slot around the pydantic-ai run, before the `invoke_agent` span
  starts, as the dispatch path of `unified.py` does. The slot then covers every model request of
  the run, output retries included. The per-request hook `model_call_slot_capability` and the
  `capabilities` argument of `run_structured_output`, which only that hook used, are deleted.
- `network.model_call_slot(model)` takes a slot of the tier of the model: `local` when
  `is_local_tier` of `ai/spend/pricing.py` accepts the model name, else `hosted`. Each tier has its
  own pool of `threading.Semaphore` slots. `_is_local_tier` becomes the public `is_local_tier`.
- The wait for a slot is an `ai.llm.model_call_slot` span with `llm.model_call.tier`,
  `llm.model_call.slots` and `llm.model_call.slot_wait_seconds`, an observation of the new
  histogram `devops_cli_ai_model_call_slot_wait_seconds` with the labels `tier` and `outcome`, and
  a count in the new gauge `devops_cli_ai_model_call_slot_waiting` with the label `tier`. A wait
  longer than the slot timeout raises `AIClientError` and records `outcome="timeout"`. This is the
  pattern of `_wait_for_gateway_slot` in the same module.
- `service.model_call_concurrency` (default 1) sets the slots of the local tier. The new setting
  `service.model_call_concurrency_hosted` (default 4) sets the slots of the hosted tier. The new
  setting `service.model_call_slot_timeout_seconds` (default 1800) sets the timeout.
- `docs/TELEMETRY.md` (through `docs/generator.py`), `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`,
  item 17 of `docs/CLUSTER.md` and the docstring of `roadmap/stage/stage_job.py` name the tiers.

The slot limits the model calls of a service, and the wait is telemetry that a dashboard and an
alert read. Both are observable, so the change carries spec deltas.

## Acceptance criteria

Copied from the issue:

- A test sets `network.set_model_call_limit(1)`, holds the slot in one thread, and runs `chat_structured` with a pydantic-ai test model in a second thread. It frees the slot after a delay. The test proves that the `chat` span starts after the slot is free. It also proves that an `ai.llm.model_call_slot` span records the wait, and that `devops_cli_ai_model_call_slot_wait_seconds` has one observation with `outcome="ok"`.
- A test proves that a wait longer than the timeout raises `AIClientError` and records `outcome="timeout"`.
- A test proves that the gauge of waiting calls is 1 while a call waits and 0 after it takes the slot.
- A test proves that a local-tier call does not wait while a hosted-tier call holds its slot, and that two local-tier calls still run one at a time.
- After the release is live in the cluster and the homelab overrides sync, over 24 h:
  - TraceQL `{ resource.service.name = "roadmap-service" && name =~ "chat .*" } >> { name = "ai.llm.model_call_slot" }` returns 0 spans.
  - TraceQL `{ resource.service.name = "roadmap-service" && name = "ai.llm.model_call_slot" }` returns 1 span or more.
  - In 10 traces that have `ai.client.chat_structured` spans, each `chat` span under `ai.client.chat_structured` starts less than 1 s before its first `POST` span. On 2026-12-09, 6,422 s of 12,474 s of structured `chat` time came before the first `POST`. Do not use the ratio of all `POST` time to all `chat` time: the streamed replies of the tool agents keep it far from 1 (cause 6).
  - PromQL `sum by (tier, outcome) (increase(devops_cli_ai_model_call_slot_wait_seconds_count{job="roadmap-service"}[24h]))` returns a series for each tier that had calls.
  - PromQL `(sum(increase(litellm_proxy_failed_requests_metric_total{exception_status=~"429|5.."}[24h])) or vector(0)) / sum(increase(litellm_proxy_total_requests_metric_total[24h]))` is 0.01 or less after the hosted limit goes up. On 2026-12-09 it is 0. Without `or vector(0)`, the query returns no result when no 429 or 5xx series exists.

The first four criteria are tests of group 1 of tasks.md. The live criteria are the checks of the
`## Workflow follow-up` section. A histogram of devops-cli is exponential, so Prometheus stores it
as a native histogram with no `_count` series (`telemetry/instruments.py`). The live roadmap
Service on 2026-12-10 holds `devops_cli_subprocess_duration_seconds` and no
`devops_cli_subprocess_duration_seconds_count`. Thus the follow-up check reads the count with
`histogram_count`.

## Capabilities

### Modified Capabilities

- `roadmap-service-limits`: the model call limit is a limit for each model tier with a timeout,
  and a structured call takes its slot before its model run.
- `llm-slot-wait`: a model call that waits for a slot of the Service records a span, a histogram
  observation and a count in a gauge of waiting calls.

## Impact

- `src/devops_cli/ai/client/network.py`, `structured.py`, `unified.py`: the slot pools, the
  telemetry and the place of the slot.
- `src/devops_cli/ai/spend/pricing.py`, `src/devops_cli/roadmap/job_grade_report.py`: the public
  `is_local_tier`.
- `src/devops_cli/config/defaults.py`, `settings.py`, `src/devops_cli/server/service.py`: two new
  settings and the call that installs the limits.
- `src/devops_cli/telemetry/instruments.py`: two new instruments.
- The live Service runs up to 4 hosted-tier calls at once through the gateway, where 1 ran before.
  The refusal ratio check of the follow-up bounds this. No homelab change is needed for the
  default limits.
- No dependency changes.

## Fits One Pull Request

The change fits one pull request: one module of slot code, two call sites, two settings, two
instruments, four test files and the generated documents.

## Feasibility

Confirmed at origin/main 9151c3ef6 (v0.324.2):

- `defaults.py:1397` sets `DEFAULT_SERVICE_MODEL_CALL_CONCURRENCY = 1`, and `service.py:951` gives
  `config.model_call_concurrency` to `network.set_model_call_limit`.
- `network.py:531-546` (`model_call_slot`) calls `sem.acquire()` with no timeout, span or metric.
  `network.py:467-489` (`_wait_for_gateway_slot`) has all three.
- `network.py:262-275` holds the slot in `Hooks(model_request=...)`, and `structured.py:441` gives
  that hook to the agent of `chat_structured`. In pydantic-ai-slim 2.80.0 (uv.lock),
  `capabilities/instrumentation.py:248-249` orders `Instrumentation` outermost, and its
  `wrap_model_request` at line 509 opens the `chat` span.
- `unified.py:473-476` takes the slot before the `ai.llm.dispatch` span. `git grep` finds no other
  caller of the slot.
- With the hook kept and the slot of the new test inside it, the new test
  `test_a_structured_call_waits_for_its_slot_before_its_chat_span` fails: the
  `ai.llm.model_call_slot` span is then a child of the `chat` span and not of
  `ai.client.chat_structured`.

## Existing Tool Considered

The Python standard library covers the slot: `threading.Semaphore.acquire(timeout=...)` gives the
pool and the timeout. The project's `trace_span` and `emit` give the span, the histogram and the
gauge. The module already has this pattern in `_wait_for_gateway_slot`. The alternatives check of
the issue looked at `anyio.CapacityLimiter`. It limits async tasks, but the worker threads of the
Service share the slot. These threads run `agent.run_sync` with no shared event loop, so
`anyio.CapacityLimiter` does not fit. The pydantic-ai `Hooks(model_request=...)` capability holds a
slot for each request, but its wait is inside the `chat` span. No library gives the per-tier pools
with their span, histogram, gauge and timeout. The build cost of the per-tier pools and their
telemetry is about 4,000 tokens to write, keep and fix them, and about 2 hours of elapsed time, from
the refine estimate of the issue. The change deletes `model_call_slot_capability`, the `capabilities`
argument of `run_structured_output`, the single `_model_call_sem` and `get_model_call_limit`,
which had no caller.

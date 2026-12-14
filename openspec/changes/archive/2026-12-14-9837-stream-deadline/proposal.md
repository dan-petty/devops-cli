# Proposal: #9837

## Why

Every implement job of the roadmap Service fails from release v0.342.3, and every stage job fails from 2026-12-14 02:28 UTC (#9837). The `agent` init container exits 1 with `UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated`.

The cause is in `GatewayCallModel` (`src/devops_cli/ai/models/gateway.py`):

- `GatewayCallModel` sends a stream through a `FallbackModel`. The `FallbackModel` reads the first event of the stream before it gives the stream to its caller (`pydantic_ai/_fallback.py:545-585`, `request_stream_until_first_event`).
- `GatewayCallModel._start_request_deadline` also gives a `request_timeout` deadline for a stream. So the caller sets that deadline on a stream that is read already. `StreamedResponse._enforce_request_deadline` refuses this with an assertion (`pydantic_ai/models/__init__.py:3632`).
- pydantic-ai gives such a deadline to a stream when the agent opens the stream before it gives it to the run (`_ContinuationStreamedResponse.prime`, `pydantic_ai/models/_continuation.py:594`). The agent opens a stream early when a capability has a `compact_history` hook or an `on_model_request_error` hook (`_agent_graph.py:5399` and `:5510-5519`, `_overflow_retry` at `_agent_graph.py:4184`).
- pydantic-ai-harness 0.81.0 moved `ClearToolResults` from a `before_model_request` hook to a `compact_history` hook. `Coder` holds `ClearToolResults`, and the agent of each roadmap job holds `Coder` (`_build_agent`, `src/devops_cli/roadmap/phases/agent.py`). Commit 0663a4e63 moved the harness to 0.81.0, and v0.342.3 is the first release with it.

## What Changes

- `GatewayCallModel._start_request_deadline` gives no deadline for a stream, as a `FallbackModel` does. pydantic-ai asks this of a model that sends its requests through other models (`Model._start_request_deadline`, `pydantic_ai/models/__init__.py:1471-1476`).
- `GatewayCallModel.request_stream` starts the `request_timeout` deadline of the call once. It gives the deadline to each send. Each send pulls its events under that deadline and under a `first_event_timeout` deadline that starts with the send.
- A call that is not streamed keeps its deadline as before.
- The change alters what a consumer sees: a streamed call of an agent with `Coder` gives a reply in place of an error. So it carries a spec delta for `ai-agent-stream-retry`.

## Capabilities

- `ai-agent-stream-retry`: ADDED requirement "A streamed gateway call gives its deadline to each send". MODIFIED requirement "One deadline over all sends of a gateway call", with scenarios for a stream that the agent opens early.

## Impact

- Code: `src/devops_cli/ai/models/gateway.py`.
- Tests: `tests/ai/models/test_gateway_call.py`.
- The implement jobs and the stage jobs of the roadmap Service run their agent again.
- The `request_timeout` deadline of a stream starts when the gateway call starts. Before, the agent graph started it a short time earlier, when it made the stream object.
- No dependency changes. pydantic-ai stays on 2.81.0 and pydantic-ai-harness on 0.81.0.
- The change fits one pull request.

## Feasibility

- The new test `test_a_stream_that_the_agent_opens_early_reads_the_reply` fails on main with the error of the jobs. The traceback goes through `_continuation.py:594` (`prime`), `_fallback.py:566` (`request_stream_until_first_event`), `_request_timeout.py:278` (`stream_under_deadline`) and `models/__init__.py:3632`.
- A probe test that is not committed built the agent with `_build_agent` of `src/devops_cli/roadmap/phases/agent.py` on the gateway model of `devops-coder` and a fake gateway. It failed on main with the same error, and passed with the fix.
- pydantic-ai-harness 0.80.0 has `before_model_request` in `compaction/_clear_tool_results.py:228`. 0.81.0 has `compact_history` at line 149. On 0.81.0, `Coder(...)._has_compact_history` is `True`, and `ClearToolResults` is the only leaf of `Coder` with the hook.
- pydantic-ai 2.80.0 has the same assertion and the same `prime` path. So pydantic-ai 2.80.0 with pydantic-ai-harness 0.81.0 would fail too. The cause is the contract that `GatewayCallModel` breaks, not a defect of pydantic-ai.

## Existing Tool Considered

- pydantic-ai `FallbackModel` sends the call, as before. It starts a deadline for each send (`pydantic_ai/models/fallback.py:460`). The change gives that deadline the `request_timeout` end of the whole call through a `WrapperModel` of each send. pydantic-ai has no setting for one `request_timeout` deadline over all models of a `FallbackModel`.
- The change deletes the attribute `_streams` of `GatewayCallModel`. `request_stream` makes the `FallbackModel` of its sends for each call.

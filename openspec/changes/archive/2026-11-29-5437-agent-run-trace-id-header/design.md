# Design

## Decisions

1. **Isolate the context variable in `src/devops_cli/ai/client/run_context.py`**: Placing `_current_run_id`, `build_run_id`, and `agent_run_context` in `devops_cli.ai.client.run_context` lets `network.py`, `openai.py`, and `roadmap/` all import them without introducing an import cycle between `ai.client` and `roadmap`. `roadmap/agent_run.py` re-exports `agent_run_context`.
2. **Dynamic per-request headers for cached `LLMClient`**: `OpenAICompatProviderMixin._openai_client` caches `openai.OpenAI` with `default_headers`. To prevent stale `x-litellm-trace-id` values across sequential runs on a cached client, `default_headers` holds only static caller headers (`User-Agent` and `x-litellm-end-user-id`), while `_prepare_params` attaches `CONST_AI_GATEWAY_TRACE_HEADER` in per-call `extra_headers` when `current_run_id()` is active. `name_gateway_caller` on pydantic-ai already runs per request and pops the header when no run id is active.
3. **Run id format**: Sanitize `job` by dropping `@<domain>` (removing `@`), folding non-`[a-z0-9_-]` runs to `-`, trimming edge separators, falling back to `"run"`, and truncating the job prefix so `<job>-<item>-<attempt>-<8 hex>` fits within 64 characters and matches `^[a-z0-9][a-z0-9_-]*-[0-9]+-[0-9]+-[0-9a-f]{8}$`.
4. **Wrap when no parent run context is active**: Job entry points (`run_stage_job`, `run_stage_agent`, `_plan_each`, `refine_one_item`, `apply_implement`, `run_step`, `run_fix_plan`) enter `agent_run_context(...)` only when `current_run_id()` is `None`, so outer job runs keep one id across inner steps.

## Rejected alternatives

- **Defining the `ContextVar` in `roadmap/agent_run.py`**: Would create an import cycle from `ai/client` into `roadmap`.
- **Using W3C `traceparent`**: Already sent for distributed traces, but LiteLLM maps `x-litellm-trace-id` / `x-litellm-session-id` to `metadata.session_id`.
- **Caching `x-litellm-trace-id` in `openai.OpenAI.default_headers`**: Would leak a prior run's id to subsequent calls outside or in another run when the client instance is reused.

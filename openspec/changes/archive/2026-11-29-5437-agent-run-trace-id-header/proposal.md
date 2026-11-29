# Proposal: #5437

## Why

The LiteLLM gateway cannot group the model calls that belong to one agent run. Existing callers send `x-litellm-end-user-id` (`gateway_caller_headers`), which identifies the service (`devops-cli` or `roadmap-service`), but no caller sends `x-litellm-trace-id`. As a result, spend and iterations for one stage, refine, or implement run are spread across separate spend rows without a shared session identifier.

## What Changes

1. Define `CONST_AI_GATEWAY_TRACE_HEADER = "x-litellm-trace-id"` in `src/devops_cli/config/constants.py`.
2. Add `src/devops_cli/ai/client/run_context.py` providing `_current_run_id` (`ContextVar[str | None]`), `current_run_id()`, `build_run_id(job, item, attempt)`, and `agent_run_context(job, item, attempt)`. Run ids follow `<job>-<item>-<attempt>-<8 hex>`, strip `@` and invalid characters, and stay within 64 characters.
3. Include `CONST_AI_GATEWAY_TRACE_HEADER` in `gateway_caller_headers()` (`src/devops_cli/ai/client/network.py`) when a run id is active, clear it in request hooks when inactive, and update `LLMClient` (`src/devops_cli/ai/client/openai.py`) so per-request headers follow the active run context across reused clients while keeping the pydantic-ai bridge hook aligned.
4. Enter `agent_run_context` at the roadmap agent run entry points (`agent_run.py`, `stage`, `refine`, `implement`, `fix_plan`).
5. Document `x-litellm-trace-id` and its run id form in a gateway section of `k8s/README.md`.

## Capabilities

### Modified Capabilities

- `gateway-caller-telemetry`: Require `x-litellm-trace-id` on gateway requests during an agent run, no trace header outside a run, sanitized run id formatting (`<= 64` chars, no `@`), `CONST_AI_GATEWAY_TRACE_HEADER`, and gateway documentation in `k8s/README.md`.

## Impact

- Code: `constants.py`, new `src/devops_cli/ai/client/run_context.py`, `network.py`, `openai.py`, `roadmap/agent_run.py`, and roadmap job runners (`stage`, `refine`, `implement`, `fix_plan`).
- Docs: `k8s/README.md`
- Tests: `tests/ai/client/test_gateway_caller_headers.py`

## Feasibility

Verified directly against `src/devops_cli/ai/client/network.py`, `src/devops_cli/ai/client/openai.py`, `src/devops_cli/ai/providers/__init__.py` (`name_gateway_caller` hook already registered on pydantic-ai gateway clients), and `src/devops_cli/roadmap/`. Live gateway spend-row verification is deferred.

## Existing Tool Considered

BerriAI/litellm (``https://github.com/BerriAI/litellm``), already in use in this repository, maps `x-litellm-trace-id` to `metadata.session_id` and tracks per-session spend and iteration limits. This change adds only the client-side run context, header propagation, tests, and documentation.

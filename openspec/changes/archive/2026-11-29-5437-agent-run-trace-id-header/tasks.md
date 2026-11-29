# Tasks

## 1. Tests (TDD First)

- [x] 1.1 Add failing tests in `tests/ai/client/test_gateway_caller_headers.py` for `CONST_AI_GATEWAY_TRACE_HEADER`, `build_run_id`, `agent_run_context`, `gateway_caller_headers`, and `LLMClient` + `build_agent` across runs and outside any run
  - Verification: `$ .venv/bin/pytest -q tests/ai/client/test_gateway_caller_headers.py`

## 2. Implementation

- [x] 2.1 Add `CONST_AI_GATEWAY_TRACE_HEADER`, `src/devops_cli/ai/client/run_context.py`, `gateway_caller_headers()` / `name_gateway_caller` updates in `network.py`, per-call trace header in `openai.py`, and wrap agent run entry points in `src/devops_cli/roadmap/`
  - Verification: `$ .venv/bin/pytest -q tests/ai/client/test_gateway_caller_headers.py tests/ai/client/test_agent_factory.py tests/roadmap/stage/ tests/roadmap/refine/`

## 3. Docs & Quality Gates

- [x] 3.1 Add the `x-litellm-trace-id` gateway section sentence to `k8s/README.md`, archive OpenSpec change `5437-agent-run-trace-id-header`, and run `devops ci` checks
  - Verification: `$ DEVOPS_CLI_CONFIG=config.example.yaml uv run devops openspec archive 5437-agent-run-trace-id-header && DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,test-tree`

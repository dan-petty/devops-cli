# Tasks

## 1. Refuse an unsafe default model and a later at-sign (behavior)

- [x] 1.1 Add failing tests in `tests/ai/benchmark/test_model_list_refusal.py`: a default model that is a URL with userinfo, a default model whose endpoint is refused, a default model with a query or fragment, the plain tagged default `qwen3:8b`, an endpoint whose path holds an at-sign for a `--models` entry and for the default model, and a command run with an unsafe `ai.model` and no `--models` that exits 1 with no request. Build every URL with userinfo from parts at run time.
  - Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py`
- [x] 1.2 Add the two default-model messages to `src/devops_cli/lang/en/errors.py` (`benchmark_default_model` and `benchmark_default_model_endpoint_query`, each naming `ai.model` and holding no value) and extend `_refuse_unsafe_entry` in `src/devops_cli/ai/benchmark/model_spec.py` to take a message scope and position, and to refuse an at-sign after the authority of an endpoint. Call it from `parse_model_list` for the default model with `field="ai.model"`.
  - Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py`
- [x] 1.3 Regenerate the command documentation for the new messages and check it.
  - Verification: `$ uv run devops docs generate` then `$ uv run devops docs check`

## 2. Prove the MCP tool refuses the same default (test-only)

- [x] 2.1 Add a test in `tests/ai/mcp/test_ai_benchmark_mcp_tool.py` that calls `ai_benchmark` with no `models` value when `ai.model` holds a value the default-model check refuses, and asserts the call fails, the reply names `ai.model`, the reply holds no part of the value, and the fake client recorded no request.
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_ai_benchmark_mcp_tool.py`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/ai/benchmark/test_model_list_refusal.py tests/ai/mcp/test_ai_benchmark_mcp_tool.py` and post the pass/fail result line in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).

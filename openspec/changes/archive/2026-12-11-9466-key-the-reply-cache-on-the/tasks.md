# Tasks

## 1. The reply cache key holds the effort that the request sends

Kind: behavior. Reads: `src/devops_cli/ai/client/unified.py`, `src/devops_cli/ai/client/structured.py`, `src/devops_cli/ai/response_cache.py`, `src/devops_cli/ai/pydantic_ai_bridge.py`. Changes: `src/devops_cli/ai/pydantic_ai_bridge.py`, `src/devops_cli/ai/client/unified.py`, `src/devops_cli/ai/client/structured.py`, `tests/ai/test_pydantic_ai_profiles_and_providers.py`.

- [x] 1.1 Add `test_a_cached_structured_reply_answers_only_a_call_at_the_same_reasoning_effort` to `tests/ai/test_pydantic_ai_profiles_and_providers.py`. It makes two `chat_structured` calls of the task `refine` on provider `gateway` with the cache on, parametrized over the efforts `(None, "low")`, `("low", None)`, `("low", "high")` and `("low", "low")`. Each pair of different efforts sends 2 requests, and the pair of the same effort sends 1. On `origin/main`, the 3 pairs of different efforts fail with 1 request
  - Verification: `$ uv run pytest -n 4 tests/ai/test_pydantic_ai_profiles_and_providers.py -k cached_structured_reply`
- [x] 1.2 Add `gateway_reasoning_effort(model_str, ai_cfg)` to `src/devops_cli/ai/pydantic_ai_bridge.py`. It gives the effort of `ai_cfg` when the provider is `gateway` or the name has a gateway prefix, and the name is not a decision model. Else it gives `None`. `_send_task_reasoning_effort` takes this value, and `_chat_cache_options` of `src/devops_cli/ai/client/unified.py` hashes it in the `reasoning_effort` slot when `supports_reasoning` is false and `chat_structured` calls it with `bridge=True`
  - Verification: `$ uv run pytest -n 4 tests/ai/test_pydantic_ai_profiles_and_providers.py`
- [x] 1.3 Add `test_a_decision_model_of_the_gateway_gets_no_task_reasoning_effort`. With `typesafe/jev-1.14` on the task `refine` and a task effort of `high`, an agent run sends no `reasoning_effort` on the Decisions route. Two `client.chat` calls with no effort and with `high` send one request with no `reasoning_effort`. The test passes on `origin/main` and fails on a key that holds the configured effort for each model
  - Verification: `$ uv run pytest -n 4 tests/ai/test_pydantic_ai_profiles_and_providers.py -k decision_model_of_the_gateway`
- [x] 1.4 Add `test_a_cached_chat_reply_answers_a_call_at_another_task_reasoning_effort`. Two `client.chat` calls of the task `refine` on provider `gateway` with the cache on, with no effort and with `low`, send one request with no `reasoning_effort`, because the driver of `client.chat` sends no effort. The test fails on a key that holds the bridge effort for a `client.chat` call, with 2 requests. `chat_structured` calls `_chat_cache_options` with `bridge=True`, and `client.chat` calls it with no `bridge`
  - Verification: `$ uv run pytest -n 4 tests/ai/test_pydantic_ai_profiles_and_providers.py -k cached_chat_reply`

## 2. The checks of the changed files pass

Kind: checks. Reads: the changed files. Changes: none.

- [x] 2.1 Run the tests of the changed modules, the linters, the type check and the spec validation
  - Verification: `$ uv run pytest -n 4 tests/ai tests/http/test_gateway_review_stall.py tests/http/test_http_egress.py tests/review/test_review_group_analysis.py tests/roadmap/test_plan_outcome.py tests/roadmap/test_roadmap_decision_step.py tests/roadmap/test_roadmap_failure.py tests/telemetry/test_library_spans.py tests/telemetry/test_telemetry.py tests/telemetry/test_usage_error_report.py`
  - Verification: `$ uv run ruff check src/devops_cli/ai/pydantic_ai_bridge.py src/devops_cli/ai/client/unified.py src/devops_cli/ai/client/structured.py tests/ai/test_pydantic_ai_profiles_and_providers.py`
  - Verification: `$ uv run mypy --strict src/devops_cli/ai/pydantic_ai_bridge.py src/devops_cli/ai/client/unified.py src/devops_cli/ai/client/structured.py`
  - Verification: `$ uv run devops openspec validate --archived`

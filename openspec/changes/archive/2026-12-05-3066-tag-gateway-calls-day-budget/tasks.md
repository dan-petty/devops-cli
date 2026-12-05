# Tasks

## 1. Tests First

- [x] 1.1 Write failing unit tests for `x-litellm-tags`, `budget_exceeded` at HTTP 422 across clients/agent_run/failure classifier, digit-free reset message, refine/implement wait without `implement.stopped` or `status/blocked`, and `docs/roadmap/model-budget.md` content
  - Verification: `$ uv run pytest -n 0 tests/ai/client/test_ai_gateway_tag_budget.py tests/roadmap/test_roadmap_budget_wait.py`

## 2. Implementation, Docs, and Verification

- [x] 2.1 Implement `x-litellm-tags` in `gateway_caller_headers`, `budget_exceeded` handling in `spend_limit_error` and callers, `gateway_budget_spend_limit` error text and `failure.py` pattern, and `implement_submit` non-blocking budget wait
  - Verification: `$ uv run pytest -n 0 tests/ai/client/test_ai_gateway_tag_budget.py tests/roadmap/test_roadmap_budget_wait.py tests/ai/client/test_ai_client_spend_limit.py tests/ai/client/test_ai_client_spent_credits.py tests/roadmap/test_roadmap_failure.py`
- [x] 2.2 Update `RoadmapProviderKeySpendLimit` alert annotations (`k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/README.md`) and add `docs/roadmap/model-budget.md` linked from `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py && uv run devops ci --check --only docs`
- [x] 2.3 Archive `3066-tag-gateway-calls-day-budget` and run `make lint`
  - Verification: `$ uv run devops openspec archive 3066-tag-gateway-calls-day-budget && make lint`

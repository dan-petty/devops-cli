# Change: Tag gateway calls and treat budget_exceeded as a wait (#3066)

## Why

No daily or per-repository spend budget bounds LiteLLM gateway calls (`devops-cli` total or per `RepoRef`), and a LiteLLM `budget_exceeded` refusal (HTTP 422) currently falls through as `AIClientError` (`provider`) instead of `AIKeySpendLimitError` (`spend_limit`), causing items to fail/block instead of waiting cleanly until the budget resets.

## What Changes

- Send comma-separated `x-litellm-tags` in `gateway_caller_headers` (`CONST_OTEL_SERVICE_NAME`, plus `RepoRef.key` when inside a `repo_scope`).
- Update `spend_limit_error` in `src/devops_cli/ai/client/models.py` (and callers in `base.py`, `openai.py`, `claude.py`, `gateway.py`, `agent_run.py`) to detect `error.type == "budget_exceeded"` at any HTTP status and raise `AIKeySpendLimitError` with a reset-aware gateway budget message (`ERRORS.ai.gateway_budget_spend_limit`, containing no digits and no key).
- Match `ERRORS.ai.gateway_budget_spend_limit` under `FailureClass.SPEND_LIMIT` in `src/devops_cli/roadmap/failure.py` and keep runner Jobs / Service reports from writing `implement.stopped` or `status/blocked` on a gateway budget wait.
- Update `RoadmapProviderKeySpendLimit` in `k8s/devops/monitoring/prometheus-rules-values.yaml` (and `k8s/README.md`) to name a spent gateway budget and its period reset without adding a new alert.
- Document day budgets (`max_budget`, `budget_duration: 1d`, `cost_per_second`, and rename rule) in `docs/roadmap/model-budget.md` linked from `docs/ROADMAP_WORKFLOW.md`.

## Impact

- Modified: `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/errors.py`, `src/devops_cli/ai/client/{network,models,base,openai,claude}.py`, `src/devops_cli/ai/gateway.py`, `src/devops_cli/roadmap/{agent_run,failure}.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/README.md`, `docs/ROADMAP_WORKFLOW.md`.
- Added: `docs/roadmap/model-budget.md`, `tests/ai/client/test_ai_gateway_tag_budget.py`, `tests/roadmap/test_roadmap_budget_wait.py`.

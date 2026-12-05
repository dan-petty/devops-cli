# tag-gateway-budgets Specification

## Purpose

Tag every LLM gateway call with `devops-cli` and the active repository key, treat `budget_exceeded` refusals as non-blocking `spend_limit` waits across rows and runner Jobs, update the spend alert, and document daily tag budgets.

## Requirements

### Requirement: Gateway call tags
Every gateway call SHALL send `x-litellm-tags` containing `devops-cli`, and a call inside a `repo_scope` SHALL also include the `key` of its `RepoRef`.

#### Scenario: Repo-scoped and global gateway headers
- **WHEN** `gateway_caller_headers()` is called inside `repo_scope("example/repo")` or with no active `RepoRef`
- **THEN** `x-litellm-tags` holds `devops-cli,example/repo` inside the scope and `devops-cli` outside it

### Requirement: Budget exceeded classification and wait
A gateway reply with `error.type == "budget_exceeded"` at any HTTP status SHALL raise `AIKeySpendLimitError` with `ERRORS.ai.gateway_budget_spend_limit` (containing no digits or keys), classify as `FailureClass.SPEND_LIMIT` in `failure.py`, and stop the active row or runner Job without changing item status or writing `implement.stopped`.

#### Scenario: HTTP 422 budget_exceeded in client, refine, and runner Job
- **WHEN** a stub gateway returns HTTP 422 with `{"error": {"type": "budget_exceeded", ...}}`
- **THEN** `spend_limit_error`, `model_call_error`, and `classify_failure` produce `AIKeySpendLimitError` / `FailureClass.SPEND_LIMIT`; refine keeps `refine.tries` and item status; and a runner Job ends with no `implement.stopped`, no `status/blocked`, and no effect on other running Jobs

### Requirement: Alert description and daily budget documentation
`RoadmapProviderKeySpendLimit` SHALL name a spent gateway budget and its period reset without adding a new alert, and `docs/roadmap/model-budget.md` SHALL document `devops-cli` and `<RepoRef.key>` `1d` budgets with `max_budget`, `budget_duration: 1d`, `cost_per_second`, and rename handling.

#### Scenario: Docs and alerting checks pass
- **WHEN** `uv run devops ci --check --only docs` and `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` run
- **THEN** both exit 0

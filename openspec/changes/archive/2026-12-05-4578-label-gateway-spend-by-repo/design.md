# Design

## Decisions

1. **Reuse `repo_scope` and `current_repo()` for repository attribution**.
   `src/devops_cli/telemetry/repo_context.py` already carries the active `RepoRef` (`key` is casefolded `owner/name`) for logs and traces. Reading `current_repo()` in `gateway_caller_headers()` ensures HTTP gateway headers stay consistent with log records and avoids adding a duplicate `ContextVar`.

2. **Carry `repo` in the `x-litellm-spend-logs-metadata` JSON header**.
   `gateway_caller_headers()` adds `"x-litellm-spend-logs-metadata": json.dumps({"repo": repo.key})` when `current_repo()` is set, and `apply_gateway_caller_headers()` pops `x-litellm-spend-logs-metadata` when outside any repository scope so reused clients never leak stale repository headers.

3. **Wrap the four runner job entry points in `repo_scope(target)`**.
   `roadmap stage` (`_stage_phase`), `roadmap implement` (`_implement_job` and `_implement_phase`), `roadmap step fix-checks` (`_run`), and `roadmap step fix-conflict` (`_run`) resolve `target` from `--repo` (or checkout origin) and wrap their execution in `with repo_scope(target):` so every `LLMClient` and `pydantic-ai` gateway request sends `repo`.

4. **Show `repo="None"` as `no repository` on the pipeline dashboard**.
   `k8s/devops/dashboards/roadmap-pipeline.json` adds `"Gateway Spend by Repository"` (`bargauge`, horizontal, `unit: "currencyUSD"`, `min: 0`) using `label_replace(sum by (repo) (increase(litellm_spend_metric_total{repo=~"$repo"}[$__range])), "repo", "no repository", "repo", "None")` with legend `{{repo}}`. Including `None` makes the panel total equal gateway spend on `ai-spend.json`. The documented series ceiling is `count(litellm_spend_metric_total) < 2000`.

5. **Scope `$job` filter requirement to `devops_cli_*` metrics**.
   `validate_roadmap_pipeline_dashboard` continues enforcing `$job` on every `devops_cli_*` query and `$repo` on every repo-scoped or `by (repo)` query, without forcing `$job` onto LiteLLM gateway series (`litellm_spend_metric_total`, whose Prometheus job is `llm-gateway`).

## Rejected alternatives

- **Adding a new `ContextVar` in `network.py`**: Rejected because it duplicates `repo_scope` and could drift from log attribution.
- **Injecting `metadata.repo` inside JSON request bodies**: Rejected because three callers plus `pydantic-ai` build independent request payloads, whereas `gateway_caller_headers()` covers all of them uniformly.
- **Adding `job=~"$job"` to `litellm_spend_metric_total`**: Rejected because the dashboard's `$job` variable lists `devops_cli_*` job values (`roadmap-service`), which exclude `llm-gateway`.

# Proposal: #4578

## Why

The LiteLLM gateway already sets `custom_prometheus_metadata_labels: ["repo"]` (`dan-petty/homelab#271`, `dan-petty/homelab#430`), so `litellm_spend_metric_total` carries a `repo` label. Because `gateway_caller_headers()` sends no repository metadata and the runner job CLI entry points do not enter `repo_scope`, gateway spend shows `repo="None"` and the pipeline dashboard lacks a spend-by-repository panel.

## What Changes

- Update `gateway_caller_headers()` and `apply_gateway_caller_headers()` in `src/devops_cli/ai/client/network.py` to read `current_repo()` (`src/devops_cli/telemetry/repo_context.py`) and set `x-litellm-spend-logs-metadata` to `{"repo": "<owner/name>"}` (casefolded `RepoRef.key`) when inside a repository scope, and omit or clear the header outside any scope.
- Enter `repo_scope(target)` in the four runner job CLI entry points: `roadmap stage`, `roadmap implement` (normal and `--phase` paths), `roadmap step fix-checks`, and `roadmap step fix-conflict`.
- Add a `"Gateway Spend by Repository"` panel (USD, filtered by `$repo`, showing `repo="None"` as `no repository`, total series cap `< 2,000`) to `k8s/devops/dashboards/roadmap-pipeline.json`, update `validate_roadmap_pipeline_dashboard` (`pipeline_dashboard.py`) so `$job` is required only on `devops_cli_*` metrics while `$repo` stays required on every repo-scoped/grouped query, and add a promtool unit test case in `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`.
- Update `k8s/README.md` to document `x-litellm-spend-logs-metadata` alongside `x-litellm-trace-id`.

## Capabilities

### Modified Capabilities

- `gateway-caller-telemetry`: Send `x-litellm-spend-logs-metadata` with `{"repo": "<owner/name>"}` from `current_repo()` on gateway calls and enter `repo_scope` in the four job commands.
- `roadmap-pipeline-dashboard`: Add the `"Gateway Spend by Repository"` panel reading `litellm_spend_metric_total{repo=~"$repo"}` in USD, displaying `repo="None"` as `no repository`, and adjust `$job` validator rule for gateway metrics.

## Impact

- Modified source files: `src/devops_cli/ai/client/network.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/commands/roadmap_step_fix_checks.py`, `src/devops_cli/commands/roadmap_step_fix_conflict.py`, `src/devops_cli/grafana/pipeline_dashboard.py`.
- Modified dashboard & docs: `k8s/devops/dashboards/roadmap-pipeline.json`, `k8s/README.md`.
- Tests & fixtures: `tests/ai/client/test_gateway_caller_headers.py`, `tests/commands/` job scope tests, `tests/grafana/test_grafana_dashboards.py`, `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`.
- No secrets, no cluster Manifest changes outside dashboards, and series cardinality stays bounded (`count(litellm_spend_metric_total) < 2,000`).

## Feasibility

Verified directly against current repository source and upstream dependencies:
- `dan-petty/homelab#430` merged on 2026-11-27 and `dan-petty/homelab#271` closed completed; the gateway config already uses `custom_prometheus_metadata_labels: ["repo"]` on LiteLLM.
- `src/devops_cli/telemetry/repo_context.py` already exposes `repo_scope(repo)` and `current_repo()` returning `RepoRef.key` (`owner/name` lowercase).
- `src/devops_cli/ai/client/network.py` already defines `gateway_caller_headers()` and `name_gateway_caller` wired into both `LLMClient` and `create_pydantic_ai_provider`.
- `k8s/devops/dashboards/roadmap-pipeline.json` and `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` are in place and tested by `tests/grafana/test_grafana_dashboards.py` and `tests/prometheus/test_dashboard_queries.py`.

## Existing Tool Considered

Uses LiteLLM's built-in `custom_prometheus_metadata_labels` and `x-litellm-spend-logs-metadata` header plus Grafana and Prometheus `promtool` (all already in use). Building a custom metric proxy or sidecar would duplicate gateway spend tracking (~200,000 tokens and ~3 hours).

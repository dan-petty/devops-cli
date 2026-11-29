# Proposal: #7387

## Why
PR `#7317` removed the environment tree and environment checks from `devops-cli`. `dan-petty/homelab` now holds the environment tree and runs `devops-cli` at a pinned release, but no `devops` command exposes the checks that depend on `devops-cli` product data and helpers: declared `devops_cli_` metric names (`INSTRUMENTS` and service metric constants), the failure taxonomy (`FailureClass`), PromQL dashboard cases for `llm-stack.json` and `devops-roadmap-service.json`, and `check_secret_key_refs`.

## What Changes
- Export a product helper `sent_series()` from `src/devops_cli/telemetry/instruments.py` combining `INSTRUMENTS` and all `CONST_SERVICE_METRIC_*` names, and extract failure-class matcher parsing into `src/devops_cli/roadmap/failure.py`.
- Extract shared Grafana dashboard PromQL test-case generation into `src/devops_cli/prometheus/dashboard_queries.py` and ship the `llm-stack.yaml` and `devops-roadmap-service.yaml` case definitions under `src/devops_cli/k8s/dashboard_queries/`.
- Add `src/devops_cli/k8s/check.py` and register `devops k8s check` (`--k8s-dir`) in `src/devops_cli/commands/k8s/check.py` and `src/devops_cli/commands/k8s/__init__.py` to run all four environment-tree checks, print every finding, and exit `1` on any finding or `0` on a clean tree.
- Add help text and user messages in `src/devops_cli/lang/en/help.py` and `src/devops_cli/lang/en/messages.py`, regenerate `docs/CLI_REFERENCE.md`, and add CLI documentation in `docs/CLI_REFERENCE.md`.

## Capabilities
### New Capabilities
- `k8s-environment-check`: Check an environment tree for unsent `devops_cli_` dashboard metrics, unknown failure classes, dashboard `promtool` cases, and missing `cluster-secrets.toml` Secret rows via `devops k8s check`.

## Impact
- `dan-petty/homelab` CI can run one command (`devops k8s check --k8s-dir k8s`) to execute all product-coupled checks on the environment tree.
- `tests/prometheus/test_dashboard_queries.py`, `tests/prometheus/test_implement_failure_labels.py`, and `tests/telemetry/test_telemetry_instruments.py` share product helpers instead of duplicating logic.

## Feasibility
Confirmed against `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/failure.py`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/k8s/environment.py`, `tests/prometheus/test_dashboard_queries.py`, and `dan-petty/homelab`'s `k8s/monitoring/dashboards/{llm-stack,devops-roadmap-service}.json`.

## Existing Tool Considered
Alternatives check recorded `in-use` for `prometheus/prometheus` (`promtool`): `promtool test rules` evaluates PromQL dashboard cases, while `devops-cli` supplies the product series registry, failure taxonomy, and `check_secret_key_refs`.

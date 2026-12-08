# Proposal: #8887

## Why

Tracker `#4833` captures and ranks `devops` CLI usage errors, but no scheduled step reconciles proposal rows into GitHub issues. Operators and agents must run `devops telemetry usage-errors` by hand, and removed commands such as root `ci` and `wait` under `pr` and `gh pr` still appear as actionable proposal candidates instead of `by_design` hints.

## What Changes

- Add `roadmap.usage_errors` (`RoadmapUsageErrorsConfig`, `mode: RowMode` defaulting to `"plan"`) in `src/devops_cli/config/defaults.py` and `src/devops_cli/config/settings.py`, and set `roadmap.usage_errors.mode: plan` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`.
- Add `src/devops_cli/roadmap/steps/usage_errors.py` and `src/devops_cli/commands/roadmap_step_usage_errors.py`, registered as `devops roadmap step usage-errors` in `src/devops_cli/commands/roadmap_step.py`.
- Filter Loki `agent` ranking rows from `build_usage_error_report` to keep rows with `is_proposal=True`, class other than `resolved` or `hinted`, and a live `command_path`; group them by `(command_path, proposal_class)` with kind `docs` for `help_candidate` and `feat` otherwise; and reconcile through `reconcile_finding_issues` while preserving masked `<value>` tokens.
- Add `by_design` entries to `src/devops_cli/core/usage_hints.yaml` for root `ci`, `pr wait`, and `gh pr wait`.
- Add daily CronWorkflow `k8s/devops/cronworkflow-roadmap-usage-errors.yaml`, WorkflowTemplate `k8s/devops/workflowtemplate-roadmap-usage-errors.yaml`, and Loki egress NetworkPolicy `k8s/devops/networkpolicy-roadmap-usage-errors.yaml`, plus `k8s/devops/kustomization.yaml` and admission policy updates.

## Capabilities

### New Capabilities
- `roadmap-usage-errors`: Scheduled `devops roadmap step usage-errors` reconciler, `by_design` hint rows for `ci` and `wait`, and Argo CronWorkflow / Loki egress manifests.

## Impact

- Reuses `build_usage_error_report` (`src/devops_cli/telemetry/usage_error_report.py`) and `reconcile_finding_issues` (`src/devops_cli/roadmap/finding_issues.py`).
- Runs in mode `plan` by default until cluster plan logs meet evaluation criteria and a pull request switches `roadmap.usage_errors.mode` to `on`.

## Feasibility

Verified against `src/devops_cli/telemetry/usage_error_report.py`, `src/devops_cli/roadmap/finding_issues.py`, `src/devops_cli/roadmap/steps/docs_audit.py`, `src/devops_cli/core/usage_hints.yaml`, and `k8s/devops/`.

## Existing Tool Considered

Reuses the existing fingerprint filer `reconcile_finding_issues` and Loki usage-error ranking helper `build_usage_error_report`. Rejected a separate issue filer, Prometheus alerting webhook, or adding `devops_cli_usage_error_total` rows to the project review catalog. Build cost stays small (~30k tokens) by adapting existing shared modules.

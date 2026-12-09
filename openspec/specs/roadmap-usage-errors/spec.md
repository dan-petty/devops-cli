# roadmap-usage-errors Specification

## Purpose

Reconcile ranked CLI usage-error proposals from Loki into fingerprint-keyed finding issues via `devops roadmap step usage-errors` and document removed `ci` and `wait` paths as `by_design` hints.

## Requirements

### Requirement: Usage-errors roadmap step command and setting
The CLI SHALL provide `devops roadmap step usage-errors` accepting `--repo`, `--loki-url`, `--confirm`, and `--dry-run` with `@dry_run_class("request-plan")`, and `roadmap.usage_errors.mode` SHALL have type `RowMode` with default `plan`.

#### Scenario: Mode gating and dry-run make zero writes
- **WHEN** `run_usage_errors` executes with `mode="off"`, `mode="plan"`, or `dry_run=True`
- **THEN** `mode="off"` and `dry_run=True` send zero network requests, and `mode="plan"` performs zero GitHub issue writes

### Requirement: Filtered grouping and safe finding issue bodies
The step SHALL fetch 7-day `agent` rows from Loki via `build_usage_error_report`, keep live-command proposal rows other than `resolved` and `hinted`, group by `(command_path, proposal_class)` as `docs` for `help_candidate` or `feat` otherwise, pass groups to `reconcile_finding_issues`, and render each finding with kind, path, typed name (preserving `<value>`), suggestion, count, days, callers, and class.

#### Scenario: Plan creates and updates only eligible proposal groups
- **WHEN** `run_usage_errors` evaluates two `flag_candidate` rows on one live command path, one proposal row matching an open finding issue, one `resolved` row, and one proposal row on an absent command path in mode `plan`
- **THEN** the plan contains one new issue create, one open-issue body update, and skips both the `resolved` row and the absent command path row

### Requirement: By-design hints for removed ci and wait commands
`src/devops_cli/core/usage_hints.yaml` SHALL define `by_design` hint rows for root `ci`, `pr wait`, and `gh pr wait` so `devops ci` *(example)* and `devops pr wait` *(example)* exit with code 2 and display their hints.

#### Scenario: Removed commands display by-design hints
- **WHEN** `devops ci` *(example)* or `devops pr wait` *(example)* runs on the CLI
- **THEN** the CLI exits with code 2 and prints the matching `by_design` hint line

### Requirement: Scheduled usage-errors CronWorkflow and Loki egress policy
`k8s/devops/` SHALL declare a daily CronWorkflow, a WorkflowTemplate referencing `roadmap-usage-errors`, `roadmap.usage_errors.mode: plan` in both `configmap.yaml` and `configmap-sandbox.yaml`, and a NetworkPolicy admitting egress from `app.kubernetes.io/component: roadmap-usage-errors` pods to `logging` on TCP port 3100.

#### Scenario: Kubernetes manifests validate cleanly
- **WHEN** `devops k8s lint k8s/devops` runs
- **THEN** the manifests validate with zero errors

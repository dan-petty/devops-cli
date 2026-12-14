# roadmap-outcome-monitoring Specification

## Purpose

Expose roadmap plan/implement token efficiency, decision-point distributions, and decision fallback alerting in the Telemetry dashboard and Prometheus rules (#4868, #8466).

## Requirements

### Requirement: Roadmap outcome panels
The `Roadmap Job Success` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL hold these six panels and no other outcome or decision panel: `Outcomes: plan PRs per day by repository`, `Outcomes: tokens per plan PR`, `Outcomes: tokens per ready implement PR`, `Decisions: decisions per hour by point, resolver and band`, `Decisions: fallback share by point`, and `Decisions: rule and model agreement (7 d)`.

#### Scenario: Dashboard lint accepts the new panels
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** The lint exits 0 and reports no error for `roadmap-service-telemetry.json`.

#### Scenario: List the outcome and decision panels of the dashboard
- **WHEN** `git grep -o -E '"title": "(Outcomes|Decisions):[^"]*"' -- k8s/devops/dashboards/roadmap-service-telemetry.json` runs
- **THEN** it prints `Outcomes: plan PRs per day by repository`, `Outcomes: tokens per plan PR`, `Outcomes: tokens per ready implement PR`, `Decisions: decisions per hour by point, resolver and band`, `Decisions: fallback share by point`, and `Decisions: rule and model agreement (7 d)`, and no other line.

### Requirement: Prometheus fallback alert
The fallback-share alert SHALL be a Prometheus rule in group `roadmap-service-outcomes` of `serverFiles.devops_cli_alerting_rules.yml` in `k8s/devops/monitoring/prometheus-rules-values.yaml` that fires when the share of `devops_cli_decision_point_total` with resolver `fallback` is over 20% for 1 hour.

#### Scenario: The fallback rule fires at its threshold
- **WHEN** `promtool test rules tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml` runs
- **THEN** promtool reports `RoadmapServiceDecisionFallbackHigh` firing for a 21% share and quiet for a 19% share.

### Requirement: Promtool case registration
Group `roadmap-service-outcomes` SHALL be listed with `tests/fixtures/prometheus_rules/roadmap_service_outcomes_tests.yaml` in `RULE_GROUP_TESTS` of `tests/prometheus/test_k8s_monitoring_alerting.py`.

#### Scenario: The alerting tests accept the new group
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** The test command exits 0 and reports no failed test.

### Requirement: Runbook entry
`RoadmapServiceDecisionFallbackHigh` SHALL have a row in the Alerting table of `k8s/README.md` and in the Roadmap service alert table of `docs/CLUSTER.md` naming its threshold, severity, and runbook action.

#### Scenario: The docs check accepts the alert rows
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** The docs check exits 0 and reports no error.

### Requirement: Outcome fit uses the three-day held grade gate
`run_weekly_outcome_fit` MUST take the held grade of each job from `evaluate_held_grade` over `JobOutcomeData.daily_snapshots` in place of the one-window `is_job_held` gate, proposing no cap or cut change at 2 consecutive held daily checks and tuning only at 3 or more consecutive held daily checks with ratio >= 0.80.

#### Scenario: Two held daily checks stay untuned and three held daily checks tune
- **WHEN** `run_weekly_outcome_fit` runs on 2 consecutive held daily snapshots and then on 3 consecutive held daily snapshots with ratio >= 0.80
- **THEN** 2 daily checks propose no cap change and open no pull request, and 3 daily checks tune the cap and open one draft pull request

### Requirement: Weekly outcome-fit step command
`devops roadmap step outcome-fit` (`@dry_run_class("request-plan")`) SHALL print one JSON report line and open no pull request without `--confirm`, SHALL pass a `PullWriter` with `--confirm`, and SHALL send zero network requests with `--dry-run`.

#### Scenario: Step modes behave as specified
- **WHEN** `devops roadmap step outcome-fit` runs in plan, `--confirm`, and `--dry-run` modes under `tests/roadmap/test_roadmap_outcome_fit.py`
- **THEN** all mode checks pass with exit 0

### Requirement: Weekly outcome-fit CronWorkflow manifests
`k8s/devops/` SHALL include `cronworkflow-outcome-fit.yaml` (`30 6 * * 1`, `Forbid`), `workflowtemplate-outcome-fit.yaml` (mutex `outcome-fit`, `--skip-if-paused`), and `networkpolicy-outcome-fit.yaml` (Loki TCP 3100), listed in `k8s/devops/kustomization.yaml`, `docs/CLUSTER.md`, and `docs/ROADMAP_WORKFLOW.md`.

#### Scenario: Manifest and doc checks pass
- **WHEN** `tests/commands/k8s/test_k8s_devops_stack.py`, `tests/docs/`, `kubeconform`, `kube-linter`, and `argo-lint` run
- **THEN** all exit 0

# github-settings-drift Specification

## Purpose

Schedule nightly read-only OpenTofu plans across configured GitHub settings stacks and alert on drift or run failures.

## Requirements

### Requirement: Nightly Argo WorkflowTemplate and CronWorkflow for GitHub settings drift
`k8s/devops/` SHALL provide WorkflowTemplate and CronWorkflow `github-settings-drift`, listed in `k8s/devops/kustomization.yaml`. The WorkflowTemplate SHALL resolve `tf.stacks` entries having `repo` and a `tf/github/` path, run parallel stack checks with `automountServiceAccountToken: true` as ServiceAccount `github-settings-drift`, `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK=true`, `KUBE_IN_CLUSTER_CONFIG=true`, and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` only.

#### Scenario: Manifest validation passes and stacks resolve from config
- **WHEN** `kubeconform`, `kube-linter`, and `argo-lint` validate `k8s/devops/`
- **THEN** all validators pass with nested timeouts (`tofu` < step < `activeDeadlineSeconds`) and parallel steps over `tf/github/` stacks

### Requirement: Alert rule on first failed github-settings-drift Workflow
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define `GitHubSettingsDriftFailed` reading `argo_workflows_workflowtemplate_triggered_total{name="github-settings-drift",phase="Failed"}`, firing when the failure series first appears and remaining quiet for `Succeeded` runs.

#### Scenario: First failure fires and healthy run stays quiet in promtool
- **WHEN** `promtool` evaluates a new `Failed` counter sample and a `Succeeded`-only series for `github-settings-drift`
- **THEN** `GitHubSettingsDriftFailed` fires on the first failure and raises no alert on healthy runs

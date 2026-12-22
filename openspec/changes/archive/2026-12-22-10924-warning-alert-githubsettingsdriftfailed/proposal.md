# Proposal

## Why

Warning alert `GitHubSettingsDriftFailed` fires when a Workflow of WorkflowTemplate `github-settings-drift` ends in phase `Failed` in the last hour (#10924). The `plan-stack` container maps the drift exit code 2 of `devops tf drift` and of `devops tf plan -detailed-exitcode` to a `Failed` node and a `Failed` Workflow, so a run that ran its check and found drift raises the same alert as a run that stopped with an error.

Cause: the `plan-stack` container of `k8s/devops/workflowtemplate-github-settings-drift.yaml:143-150` exits with the exit code of `devops tf drift` or `devops tf plan -detailed-exitcode`, which is 2 when there is drift (`src/devops_cli/commands/tf.py:885-889`, `tests/commands/test_tf.py:197-205`), so a drift finding ends the Workflow in phase `Failed` and fires `GitHubSettingsDriftFailed`.

## What Changes

- WorkflowTemplate `github-settings-drift` maps exit code 2 of `devops tf drift` and of `devops tf plan -detailed-exitcode` in the `plan-stack` container to exit 0. A drift finding ends the `plan-stack` node and the Workflow in phase `Succeeded`, and the log of the node holds the drift report.
- Exit code 1 (no state read, state read error, plan error, failed check or unknown check) and every other non-zero exit code, such as timeout 124, stay the exit code of the container. A real check error ends the Workflow in phase `Failed`, so `GitHubSettingsDriftFailed` fires.
- The `resolve-stacks` step keeps its exit 1 when no `tf.stacks` entry has a `repo` and a path under `tf/github/`, so that run still ends `Failed`.
- The summary of `GitHubSettingsDriftFailed` in `k8s/devops/monitoring/prometheus-rules-values.yaml` no longer says `or found drift`, and `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml` pins the new summary. The rule expression, its labels, its `for` value and the description stay as they are.
- The `GitHubSettingsDriftFailed` row of the Alerting table in `k8s/README.md` states that a drift finding ends the Workflow `Succeeded` and that the alert reports a failed run.
- The WorkflowTemplate behavior is observable, so the change carries a spec delta for `github-settings-drift`: one ADDED requirement for the exit code mapping and one MODIFIED requirement whose live scenario recorded a `plan-stack` node ending `Failed` with exit code 2.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-settings-drift`: the ADDED requirement "A drift finding ends the Workflow in phase Succeeded" states the exit code mapping and the error code that still fails, and the MODIFIED requirement "The plan-stack container main mounts the token of its ServiceAccount" keeps its mount rule and updates the live scenario to an all-`Succeeded` `plan-stack` run.

## Impact

- Manifests: `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Fixture: `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`.
- Document: `k8s/README.md`.
- No change to `src/`, to a test under `tests/` that asserts code behavior, to the alert expression or thresholds, to the CronWorkflow, to the pod token mounts or to a dependency. No new setting, secret, egress rule or manifest.

## Feasibility

**Premise verdict:** holds

- `k8s/devops/workflowtemplate-github-settings-drift.yaml:143-150` (origin/main) keeps the exit code of `devops tf drift` in `drift_rc` and of `devops tf plan -detailed-exitcode` in `plan_rc`, then exits with `$plan_rc` when it is not 0 and otherwise with `$drift_rc`. Thus exit code 2 fails the `plan-stack` node, and Argo ends the Workflow `Failed`.
- `src/devops_cli/commands/tf.py:885-889` gives the exit codes of `devops tf drift`: 0 for no drift and all checks passed, 1 for no state read, state read error, plan error, failed check or unknown check result, and 2 for drift (a counted `resource_drift` entry or an output change, `src/devops_cli/tf/analysis.py:583-597`). `tests/commands/test_tf.py:197-205` shows that `devops tf plan -detailed-exitcode` keeps exit code 2 when the plan holds changes.
- The alert rule at `k8s/devops/monitoring/prometheus-rules-values.yaml:857-870` reads `argo_workflows_workflowtemplate_triggered_total{name="github-settings-drift",phase="Failed"}`; its promtool cases are at `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:135-160`. The summary text is at `k8s/devops/monitoring/prometheus-rules-values.yaml:869` and `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:149`.
- A probe of the proposed shell decision with `bash -c` prints `drift=0 plan=0 -> 0`, `drift=2 plan=0 -> 0`, `drift=0 plan=2 -> 0`, `drift=2 plan=2 -> 0`, `drift=1 plan=0 -> 1`, `drift=0 plan=1 -> 1`, `drift=1 plan=2 -> 1`, `drift=2 plan=1 -> 1` and `drift=124 plan=0 -> 124`. Thus exit code 2 no longer fails and exit code 1 and timeout 124 do.
- The issue says that `RepositorySettingsDrift` already reports the drift. That alert reads `devops_cli_repos_drift_rows{job="repos-drift"}` (`k8s/devops/monitoring/prometheus-rules-values.yaml:907-915`), which `devops repos onboard --all --plan` sets (`src/devops_cli/github/onboard/drift.py:1-12`) and not `devops tf drift`. This checkout holds no `tf/github` root and no live state, so the plan cannot confirm that the two checks cover the same settings; the plan follows the exit code mapping that the issue's design chooses and changes no alert expression.
- No merged change names `GitHubSettingsDriftFailed` (the run's merged-change list is empty), and no open pull request of the snapshot touches `k8s/devops/workflowtemplate-github-settings-drift.yaml` or the alert. The cause stays in this tree.
- Alertmanager reported the alert as not firing when this run started. This checkout has no cluster credential, so the plan does not read the last Workflow. The post-merge check in the tasks reads the phase of the next run and the alert.
- One pull request; no dependency on another issue or pull request.

## Existing Tool Considered

The alternatives check of 2026-12-21 in the issue body gives the verdict `none` and names no tool. It records that OpenTofu holds GitHub settings drift detection in-house (ADR 0026) and that no open tool covers this alert fix. The change edits the existing `plan-stack` shell command of WorkflowTemplate `github-settings-drift` and builds no drift detector. Cost to build and test this change: about 2,000 tokens; to keep and fix it: about 200 tokens each year; elapsed time: about 20 minutes. Internal code deleted: none.

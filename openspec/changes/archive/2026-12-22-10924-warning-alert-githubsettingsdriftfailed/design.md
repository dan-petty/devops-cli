# Design

## Context

See `proposal.md` - Why. WorkflowTemplate `github-settings-drift` checks each `tf/github/` stack with `devops tf drift` and `devops tf plan -detailed-exitcode -lock=false` inside the `plan-stack` container (`k8s/devops/workflowtemplate-github-settings-drift.yaml:137-150`). The shell script keeps the exit code of each command in `drift_rc` and `plan_rc`, then exits with `plan_rc` when it is not 0 and otherwise with `drift_rc`.

`devops tf drift` exits 0 when there is no counted drift and all checks pass, 1 for no state read, a state read error, a plan error, a failed check or an unknown check result, and 2 for a counted `resource_drift` entry or an output change (`src/devops_cli/commands/tf.py:885-889`, `src/devops_cli/tf/analysis.py:583-597`). `devops tf plan -detailed-exitcode` keeps exit code 2 of `tofu plan` when the plan holds changes and writes the plan to stdout (`tests/commands/test_tf.py:197-205`, `_run_tofu` at `src/devops_cli/commands/tf.py:138-163`). The node therefore fails on a drift finding and on a check error alike.

The alert `GitHubSettingsDriftFailed` reads `argo_workflows_workflowtemplate_triggered_total{name="github-settings-drift",phase="Failed"}` and has no wait (`k8s/devops/monitoring/prometheus-rules-values.yaml:857-870`). Argo marks a Workflow `Failed` when a `plan-stack` container exits non-zero.

## Goals / Non-Goals

**Goals:**

- Map exit code 2 of `devops tf drift` and of `devops tf plan -detailed-exitcode` to exit 0 in the one `plan-stack` shell command, so a drift finding ends the Workflow `Succeeded`.
- Keep exit code 1 and every other non-zero exit code as the container exit code, so a check error still ends the Workflow `Failed` and fires `GitHubSettingsDriftFailed`.
- Keep the alert expression, its labels and its `for` value; make its summary describe a failed check.

**Non-Goals:**

- Change `devops tf drift`, `devops tf plan` or their exit codes.
- Add a drift alert, a metric or a new WorkflowTemplate step.
- Change `resolve-stacks` or the failure of a run with no GitHub stack.
- Change the alert threshold, `ttlStrategy`, `podGC` or any pod token mount.

## Decisions

### D1: Map the two exit codes in the `plan-stack` shell command

Replace the exit block at `k8s/devops/workflowtemplate-github-settings-drift.yaml:143-150` with this order: when `drift_rc` is neither 0 nor 2, exit `drift_rc`; when `plan_rc` is 2, exit 0; else exit `plan_rc`. The resulting script exits 0 when both commands exit 0 or 2, exits 1 when either command exits 1, and exits any other code such as timeout 124.

Both commands need the mapping. `devops tf drift` exits 2 on counted drift or an output change (`src/devops_cli/commands/tf.py:888-889`). `devops tf plan -detailed-exitcode` exits 2 on any plan change, including a change of an attribute that `devops tf drift` ignores, such as the computed `etag` (`src/devops_cli/commands/tf.py:878-883`, `src/devops_cli/tf/analysis.py:586-587`). With both mapped, a run that finds drift or an ignored change ends `Succeeded`, and a state read error, plan error, failed check or unknown check (`src/devops_cli/commands/tf.py:887`) ends `Failed`.

The node log still holds the drift report of `devops tf drift` or the error line `tofu plan stopped with exit code 2` that `tofu_failure` builds (`src/devops_cli/tf/analysis.py:68-81`), so the report stays visible in Loki after the Workflow ends `Succeeded`.

### D2: Keep exit code 1 and other non-zero codes failing

`devops tf drift` gives exit code 1 to every check error (`src/devops_cli/commands/tf.py:887`) and `devops tf plan -detailed-exitcode` gives exit code 1 to a `tofu plan` error; the `timeout` wrapper gives 124. The step exits with each of these codes, so the Workflow ends `Failed` and `GitHubSettingsDriftFailed` fires. `resolve-stacks` also keeps exit code 1 when `devops tf drift-stacks --json` finds no stack (`k8s/devops/workflowtemplate-github-settings-drift.yaml:70-73`).

### D3: Update the alert summary and its promtool case

The summary at `k8s/devops/monitoring/prometheus-rules-values.yaml:869` says `GitHub settings drift check failed or found drift`. A drift finding no longer fires the alert, so the summary becomes `GitHub settings drift check failed`. The description at `:870` stays true: a Workflow ended in phase `Failed` in the last hour. The expression at `:858-864`, the labels at `:866-867` and the `for` value at `:865` do not change. `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:149-150` pins the exact annotation text, so the same summary changes in that case; the healthy `Succeeded` case at `:152-160` needs no edit.

### D4: State the behavior in the Alerting table row

The row of `GitHubSettingsDriftFailed` at `k8s/README.md:331` is the operator runbook. Add that a drift finding ends the Workflow `Succeeded` and that the alert reports a failed run. Keep the existing `resolve-stacks` step, since that failure is unchanged.

## Rejected alternatives

- **Suppress `GitHubSettingsDriftFailed` while `RepositorySettingsDrift` is active, or silence the alert.** The alert reads only `phase="Failed"` (`k8s/devops/monitoring/prometheus-rules-values.yaml:857-864`), so a suppression rule would also hide a state read error, plan error or failed check that occurs while drift is present. The check error still ends the Workflow `Failed` and must alert.
- **Raise a threshold or delete the alert.** The Workflow stays `Failed` on a drift finding (`k8s/devops/workflowtemplate-github-settings-drift.yaml:147-150`), so the failed run and its log line stay, and `GitHubSettingsDriftFailed` fires at `for: 0m` (`k8s/devops/monitoring/prometheus-rules-values.yaml:865`). A threshold does not fix the exit code.
- **Exit 0 for every non-zero code.** `devops tf drift` gives exit code 1 to no state read, a state read error, a plan error, a failed check and an unknown check (`src/devops_cli/commands/tf.py:887`), and `tofu_failure` keeps the child exit code of a broken `tofu plan` (`src/devops_cli/tf/analysis.py:68-81`). Exiting 0 on those codes would hide a broken check.
- **Add an `--exit-zero` flag to `devops tf drift` and `devops tf plan`.** The documented exit codes of `devops tf drift` (`docs/commands/tf.md:320-324`) and the pass-through rule of `devops tf plan` (`tests/commands/test_tf.py:197-205`) serve manual runs too (`docs/ROUTINE_TASKS.md:477-478`). A new option changes the command surface and the generated documents, while the WorkflowTemplate is the only caller in `k8s/` that needs the mapping (`git grep -n "tf drift\b\|detailed-exitcode" -- k8s/ src/devops_cli/commands/` lists only this template and the unrelated `infra drift` option).
- **Add a new alert or metric for the OpenTofu drift report.** The issue's design asks that a drift finding end `Succeeded` and names `RepositorySettingsDrift` as the drift report. A new alert is outside the issue and needs a new series and promtool cases; this change keeps no new series.

## Risks / Trade-offs

- **The overlap with `RepositorySettingsDrift` is unconfirmed.** The alert reads `devops_cli_repos_drift_rows{job="repos-drift"}` (`k8s/devops/monitoring/prometheus-rules-values.yaml:907-915`), which `devops repos onboard --all --plan` sets (`src/devops_cli/github/onboard/drift.py:1-12`) and not `devops tf drift`. A drift finding now ends the Workflow `Succeeded` and stays in the `plan-stack` log. If the two checks do not cover the same settings, the drift report has no alert; the Open Questions section records this.
- **The incident run is not readable offline.** This checkout has no cluster credential, so the plan cannot confirm that the last failed Workflow failed on exit code 2 rather than exit code 1. The post-merge check reads the phase and log of the next run.
- **The `tofu plan` error line stays in a successful log.** `devops tf plan` prints `tofu plan stopped with exit code 2` before the script maps the code to 0 (`src/devops_cli/tf/analysis.py:68-81`). A reader of Loki sees that line with a `Succeeded` Workflow; the Workflow phase and the alert distinguish a drift finding from a check error.
- **The manifest checks do not run the shell command.** `argo-lint` and `kubeconform` check the manifest form only; the live scenario of the spec runs the next nightly Workflow. The post-merge check in the tasks confirms it.

## Migration Plan

1. Merge the change. Argo CD syncs WorkflowTemplate `github-settings-drift`, the alert rule and the Alerting document; no data or Secret changes.
2. The next nightly run of CronWorkflow `devops/github-settings-drift` at 06:15 UTC uses the new template. A drift finding ends `Succeeded` and a check error ends `Failed`.
3. Rollback is a revert of the commit and a sync. A drift finding then ends `Failed` again.

## Open Questions

- The issue says that `RepositorySettingsDrift` already reports the drift. That alert reads `devops_cli_repos_drift_rows{job="repos-drift"}` (`k8s/devops/monitoring/prometheus-rules-values.yaml:907-915`), which `devops repos onboard --all --plan` sets (`src/devops_cli/github/onboard/drift.py:1-12`), not `devops tf drift`. This checkout holds no `tf/github` root and no live state, so the plan cannot confirm that the two checks cover the same settings. The change follows the issue's exit code mapping and adds no alert; a follow-up issue can decide whether the OpenTofu drift needs its own alert or report.
- The issue does not say which exit code ended the Workflow in the incident. This checkout has no cluster credential, so the plan cannot read that Workflow. The post-merge check reads the next run.

# Tasks

## 1. The Workflow maps a drift finding to exit 0

Kind: manifests. Reads: `k8s/devops/workflowtemplate-github-settings-drift.yaml`, `src/devops_cli/commands/tf.py`, `tests/commands/test_tf.py`. Changes: `k8s/devops/workflowtemplate-github-settings-drift.yaml`.

- [ ] 1.1 In `k8s/devops/workflowtemplate-github-settings-drift.yaml`, update the header comment at lines 1-3 to state that a drift finding ends the Workflow `Succeeded` and a check error ends it `Failed` (#10924). In the `plan-stack` container `args` block at lines 137-150, replace the exit block so that `drift_rc` 2 and `plan_rc` 2 map to exit 0, while `drift_rc` 1, `plan_rc` 1 and every other non-zero exit code (such as timeout 124) still exit with that code. Use this order: when `drift_rc` is neither 0 nor 2, exit `$drift_rc`; when `plan_rc` is 2, exit 0; else exit `$plan_rc`. Keep `set -eu`, the clone, `devops tf init`, the `timeout 900` wrappers and the two commands unchanged.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 2. The alert summary names a failed check

Kind: manifests. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`. Changes: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`.

- [ ] 2.1 In `k8s/devops/monitoring/prometheus-rules-values.yaml:869`, change the `summary` of `GitHubSettingsDriftFailed` from `GitHub settings drift check failed or found drift` to `GitHub settings drift check failed`. Keep the expression, the labels, the `for` value and the description unchanged. In `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml:149`, change the expected `summary` of the first `GitHubSettingsDriftFailed` case to the same text. Change no other case.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 3. The Alerting table states that a drift finding ends Succeeded

Kind: documents. Reads: `k8s/README.md`. Changes: `k8s/README.md`.

- [ ] 3.1 In `k8s/README.md:331`, update the `GitHubSettingsDriftFailed` row of the Alerting table: state that a drift finding ends the Workflow `Succeeded` and is in the log of the `plan-stack` pod, and that the alert reports a failed run (a check error or a `resolve` step with no GitHub stack). Keep the `Do this` step and the other rows. Write the prose in ASD-STE100.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k test_each_row_of_the_alerting_table_renders_every_cell`

## 4. Integration checks

Kind: other. Reads: the files changed by this change. Changes: none.

- [ ] 4.1 Run the targeted tests, the manifest hooks, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py tests/k8s/test_github_settings_drift.py`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10924-warning-alert-githubsettingsdriftfailed --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10924-warning-alert-githubsettingsdriftfailed` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed and Argo CD syncs WorkflowTemplate `github-settings-drift` in namespace `devops`, wait for the next nightly run of CronWorkflow `devops/github-settings-drift`, and start these commands within 1 hour of the end of that run (the Workflow stays 86400 seconds after completion, `k8s/devops/workflowtemplate-github-settings-drift.yaml:29-30`): (1) `kubectl -n devops get workflows -l workflows.argoproj.io/workflow-template=github-settings-drift --sort-by=.metadata.creationTimestamp -o custom-columns=NAME:.metadata.name,PHASE:.status.phase`, whose newest row reads `Succeeded` when the run finds drift; (2) `kubectl -n devops get pods -l workflows.argoproj.io/workflow=<that workflow name> -o jsonpath='{.items[*].status.phase}'`, which reads `Succeeded` for a drift finding; (3) `argo -n devops logs <that workflow name>`, whose `plan-stack` node holds the drift report of `devops tf drift` or the line `tofu plan stopped with exit code 2` and no line `stopped with exit code 1`; (4) at the earliest 15 minutes after that run ended, `uv run devops prometheus query 'ALERTS{alertname="GitHubSettingsDriftFailed",alertstate="firing"}'`, which returns no series for that run. Post in one comment on #10924 the phase of the newest Workflow, the phase of its `plan-stack` nodes, whether the log holds the drift report, and the result of the alert query.

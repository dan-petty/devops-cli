## MODIFIED Requirements

### Requirement: Alert rule on first failed github-settings-drift Workflow
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define `GitHubSettingsDriftFailed` reading `argo_workflows_workflowtemplate_triggered_total{name="github-settings-drift",phase="Failed"}`, firing when the failure series first appears and remaining quiet for `Succeeded` runs. Its annotations SHALL name a check that failed, and SHALL NOT say that the alert fires when the check found drift.

#### Scenario: First failure fires and healthy run stays quiet in promtool
- **WHEN** `promtool` evaluates a new `Failed` counter sample and a `Succeeded`-only series for `github-settings-drift`
- **THEN** `GitHubSettingsDriftFailed` fires on the first failure and raises no alert on healthy runs

#### Scenario: The promtool cases of the alert pass
- **WHEN** `uv run pytest -q tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts_every_alert_rule` runs
- **THEN** the command exits 0. The cases of `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml` hold that a `Failed` run of the template in the last hour fires the alert with the annotations that name the failed check, that a `Succeeded` run, the result of a run with drift or with no drift, raises no alert, and that a `Failed` run older than one hour raises no alert.

### Requirement: The plan-stack container main mounts the token of its ServiceAccount
Template `plan-stack` SHALL define the projected volume `kube-api-access`, with the sources `serviceAccountToken` (`path: token`, `expirationSeconds: 3600`), ConfigMap `kube-root-ca.crt` (item `ca.crt`) and the downward API item `metadata.namespace`. It SHALL mount the volume read-only at `/var/run/secrets/kubernetes.io/serviceaccount` in container `main`, and in no other template. Argo copies the mount into `wait` under `/mainctrfs`.

#### Scenario: The validators accept the template with its token volume
- **WHEN** the tree holds the projected volume `kube-api-access`, and `uv run devops k8s lint k8s/devops`, `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run
- **THEN** each command exits 0
- **AND** kube-linter reports no finding on `k8s/devops`, the render of `k8s/devops` is valid against the schema of the CRD catalog, and the hook `argo-lint` reports `Passed`

#### Scenario: The live plan-stack pod holds the token of the ServiceAccount
- **WHEN** `kubectl -n devops get workflowtemplate github-settings-drift -o json | jq -e '.spec.automountServiceAccountToken == false and ([.spec.templates[] | select(.name == "plan-stack") | .volumes[]?.name] | index("kube-api-access") != null)'` exits 0 on the live WorkflowTemplate, and an agent then runs `NAME=$(argo -n devops submit --from cronwf/github-settings-drift -o name)`
- **AND** the agent reads the pods of node `plan-stack(...)` with `kubectl -n devops get pods -l workflows.argoproj.io/workflow="$NAME" -o json` and streams `argo -n devops logs "$NAME" --follow` while the run continues
- **AND** the agent then reads `argo -n devops get "$NAME" -o json`
- **THEN** the pod JSON holds `spec.automountServiceAccountToken` `false`, and volume `kube-api-access` has the sources `serviceAccountToken`, `configMap` and `downwardAPI` in this order
- **AND** `main` mounts `kube-api-access` at `/var/run/secrets/kubernetes.io/serviceaccount`
- **AND** `wait` mounts `exec-sa-token` at `/var/run/secrets/kubernetes.io/serviceaccount` and `kube-api-access` only at `/mainctrfs/var/run/secrets/kubernetes.io/serviceaccount`
- **AND** `init` mounts `exec-sa-token` at `/var/run/secrets/kubernetes.io/serviceaccount` and no `kube-api-access`
- **AND** the log of `main` names no missing token file
- **AND** each node `plan-stack(...)` ends `Succeeded` when its log holds the drift report of a stack, with drift or with no drift
- **AND** the log of `main` holds the drift report and the plan of the stack, and no node ends `Failed` with the message `main: Error (exit code 2)`

## ADDED Requirements

### Requirement: `devops tf drift-stack` exits 0 when the drift check ran
`devops tf drift-stack <directory>` SHALL print the read-only drift report of the stack and the output of `tofu plan -detailed-exitcode -lock=false`. It SHALL exit `0` when the drift report exits `0` or `2` and the detailed plan exits `0` or `2`. It SHALL exit `1` when the drift report exits `1`, or when the detailed plan exits with a code other than `0` or `2`.

#### Scenario: The check found drift
- **WHEN** a test in `tests/k8s/test_github_settings_drift.py` runs `devops tf drift-stack` on a stack root under `tf/github/`, the faked `tofu plan -refresh-only` child exits `2` and `tofu show -json` holds a counted `resource_drift` entry, and the faked `tofu plan -detailed-exitcode -lock=false` child exits `2` with a plan text
- **THEN** the command exits 0, and its output holds the address of the drifted resource and the plan text

#### Scenario: The check found no drift
- **WHEN** the same test runs the command, and both faked `tofu plan` children exit `0` and `tofu show -json` prints `{}`
- **THEN** the command exits 0

#### Scenario: The detailed plan failed
- **WHEN** the same test runs the command, the drift report exits `0`, and the faked `tofu plan -detailed-exitcode -lock=false` child exits `1` with the error line `Error: Failed to query available provider packages`
- **THEN** the command exits 1, and its output holds that error line

#### Scenario: The drift report failed
- **WHEN** the same test runs the command, and the faked `tofu plan -refresh-only` child exits `1` with an error line
- **THEN** the command exits 1, and its output holds that error line

### Requirement: The github-settings-drift run ends Succeeded when it finds drift
Step `plan-stack` of WorkflowTemplate `github-settings-drift` SHALL run `devops tf init` and `devops tf drift-stack` for the stack, and SHALL give no exit code of `devops tf drift` or `devops tf plan` to Argo. A run that found drift SHALL end `Succeeded`. A run SHALL end `Failed` only when a check failed or step `resolve-stacks` failed.

#### Scenario: The validators accept the step
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files`, `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run devops k8s lint k8s/devops` run
- **THEN** each command exits 0

#### Scenario: The live run with drift ends Succeeded
- **WHEN** an agent runs `kubectl -n devops get workflowtemplate github-settings-drift -o yaml | grep -c "devops tf drift-stack"`, then reads the newest run of CronWorkflow `devops/github-settings-drift` with `kubectl -n devops get workflow <name> -o json | jq -r '.status.nodes[] | select(.displayName | startswith("plan-stack(")) | .phase'` and its log with `argo -n devops logs <name>`
- **THEN** the count is at least 1, and each `plan-stack` node ends `Succeeded` unless its log holds the error of a check that failed
- **AND** no `plan-stack` node ends `Failed` with the message `main: Error (exit code 2)`

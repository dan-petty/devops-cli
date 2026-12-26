# github-settings-drift Specification

## Purpose

Schedule nightly read-only OpenTofu plans across configured GitHub settings stacks and alert on drift or run failures.

## Requirements

### Requirement: Nightly Argo WorkflowTemplate and CronWorkflow for GitHub settings drift
`k8s/devops/` SHALL provide WorkflowTemplate and CronWorkflow `github-settings-drift`, listed in `k8s/devops/kustomization.yaml`. The WorkflowTemplate SHALL resolve the stacks with `devops tf drift-stacks --json`, run parallel stack checks with `automountServiceAccountToken: false` as ServiceAccount `github-settings-drift`, `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK=true`, `KUBE_IN_CLUSTER_CONFIG=true`, and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` only.

#### Scenario: Manifest validation passes and stacks resolve from config
- **WHEN** `kubeconform`, `kube-linter`, and `argo-lint` validate `k8s/devops/`
- **THEN** all validators pass with nested timeouts (`tofu` < step < `activeDeadlineSeconds`) and parallel steps over `tf/github/` stacks

### Requirement: Alert rule on first failed github-settings-drift Workflow
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define `GitHubSettingsDriftFailed` reading `argo_workflows_workflowtemplate_triggered_total{name="github-settings-drift",phase="Failed"}`, firing when the failure series first appears and remaining quiet for `Succeeded` runs.

#### Scenario: First failure fires and healthy run stays quiet in promtool
- **WHEN** `promtool` evaluates a new `Failed` counter sample and a `Succeeded`-only series for `github-settings-drift`
- **THEN** `GitHubSettingsDriftFailed` fires on the first failure and raises no alert on healthy runs

### Requirement: The drift stack resolver fails when no GitHub stack resolves
`devops tf drift-stacks` SHALL print the `repo` and the `path` of each `tf.stacks` entry that has a `repo` and a `path` under `tf/github/`, as a JSON list with `--json`. It SHALL compare and print the path in the normal form that `TFConfig` uses, so `./tf/github/example/` gives `tf/github/example`. When no entry qualifies, it SHALL exit 1 with a message that names `tf.stacks`, and it SHALL print nothing on standard output.

#### Scenario: No entry has a repo and a tf/github/ path
- **WHEN** `devops tf drift-stacks --json` runs with `tf.stacks` empty, or with only `{path: tf/examples/aws, repo: example/stacks}` and `{path: tf/github/dan-petty}` with no `repo`
- **THEN** the command exits 1, its message names `tf.stacks`, and standard output holds no JSON list

#### Scenario: Two entries qualify
- **WHEN** `devops tf drift-stacks --json` runs with `tf.stacks` set to `[{path: tf/github/dan-petty, repo: dan-petty/homelab}, {path: ./tf/github/example/, repo: example/settings}, {path: tf/examples/aws, repo: example/stacks}]`
- **THEN** the command exits 0 and prints the JSON list `[{"repo": "dan-petty/homelab", "path": "tf/github/dan-petty"}, {"repo": "example/settings", "path": "tf/github/example"}]`

### Requirement: A run with no GitHub stack ends Failed
A run of WorkflowTemplate `github-settings-drift` that resolves no GitHub stack SHALL end Failed, so `GitHubSettingsDriftFailed` fires. An environment with no GitHub root sets `spec.suspend: true` on the CronWorkflow in its own overlay.

#### Scenario: The live run resolves no stack
- **WHEN** the live `tf.stacks` has no entry with a `repo` and a `tf/github/` path, and a run of CronWorkflow `devops/github-settings-drift` ends
- **THEN** `kubectl -n devops get workflow <name> -o jsonpath='{.status.phase}'` prints `Failed`, the log of its `resolve` pod names `tf.stacks`, and `GitHubSettingsDriftFailed` fires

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
- **AND** each node `plan-stack(...)` ends `Succeeded`
- **AND** the log of `main` of a node whose stack holds drift holds the drift report of `devops tf drift` or the line `tofu plan stopped with exit code 2`, and no node log holds the line `stopped with exit code 1`

### Requirement: github-settings-drift accepts an optional ref input
WorkflowTemplate `github-settings-drift` and `clone_argv` / `clone_repository` SHALL accept an optional `ref` input and pass `--branch <ref>` to `git clone` when `ref` is non-empty.

#### Scenario: Running with a ref clones that branch
- **WHEN** `clone_argv` or WorkflowTemplate `github-settings-drift` receives a non-empty `ref`
- **THEN** the `git clone` command includes `--branch <ref>`, and when `ref` is omitted or empty no `--branch` flag is passed.

### Requirement: A drift finding ends the Workflow in phase Succeeded
WorkflowTemplate `github-settings-drift` SHALL map exit code 2 of `devops tf drift` and of `devops tf plan` with `-detailed-exitcode` in the `plan-stack` container to exit 0, so that a drift finding ends the Workflow in phase `Succeeded`. Exit code 1 and any other non-zero exit code SHALL remain the exit code of the container, so that a check error ends the Workflow in phase `Failed`.

#### Scenario: The manifest validators accept the template
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` run
- **THEN** each command exits 0 for `k8s/devops/workflowtemplate-github-settings-drift.yaml`

#### Scenario: A live drift finding ends the Workflow Succeeded
- **WHEN** a run of CronWorkflow `devops/github-settings-drift` plans a stack whose live GitHub settings differ from the OpenTofu root, and `argo -n devops get <workflow> -o json` runs after the run ends
- **THEN** the Workflow phase is `Succeeded`, each `plan-stack(...)` node ends `Succeeded`, and the log of `main` holds the drift report of `devops tf drift` or the line `tofu plan stopped with exit code 2`

#### Scenario: A live check error ends the Workflow Failed
- **WHEN** a run of CronWorkflow `devops/github-settings-drift` has a `plan-stack(...)` container whose `devops tf drift` or `devops tf plan` with `-detailed-exitcode` ends with exit code 1
- **THEN** the `plan-stack(...)` node ends `Failed`, the Workflow phase is `Failed`, and `GitHubSettingsDriftFailed` fires

### Requirement: A drift check sets the gauge of its root
`devops tf drift` SHALL set the gauge `devops_cli_tf_drift_changes` with the labels `repo` and `stack` to the number of drifted resources and changed outputs that it counts, zero included. It SHALL set the gauge only for a root that `tf.stacks` names with its `repo`, and SHALL set nothing when it exits 1.

#### Scenario: A drift and a later clean check
- **WHEN** a check of the root `tf/example` of example-org/settings counts one drifted resource and one changed output, and a later check finds only a change of `etag`
- **THEN** the gauge of `repo="example-org/settings"` and `stack="tf/example"` is 2 and then 0

#### Scenario: A failed check
- **WHEN** a check finds a drifted resource, and a `check` block of the plan has the status `fail`
- **THEN** the command exits 1 and sets no gauge

### Requirement: Alert rule on a drift of a root
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define the warning alert `GitHubSettingsDrift`, which fires for each root whose last value of `devops_cli_tf_drift_changes{job="github-settings-drift"}` in the last 2 days is above 0. The alert SHALL name the root, and a later value of 0 SHALL end it. The drift command of the WorkflowTemplate SHALL have one `service.instance.id` for each root.

#### Scenario: A drift fires until a later check finds none
- **WHEN** `promtool` evaluates a root with the value 2 and, 24 hours later, the value 0
- **THEN** `GitHubSettingsDrift` fires for this root before the second value, names the root, and is quiet after it

#### Scenario: A root with no drift and a workstation
- **WHEN** `promtool` evaluates a root with the value 0, and a value of 2 with `job="devops-cli"`
- **THEN** no alert fires for either

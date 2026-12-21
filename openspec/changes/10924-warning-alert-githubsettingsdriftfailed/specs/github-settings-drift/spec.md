## ADDED Requirements

### Requirement: A drift finding ends the Workflow in phase Succeeded
WorkflowTemplate `github-settings-drift` SHALL map exit code 2 of `devops tf drift` and of `devops tf plan -detailed-exitcode` in the `plan-stack` container to exit 0, so that a drift finding ends the Workflow in phase `Succeeded`. Exit code 1 and any other non-zero exit code SHALL remain the exit code of the container, so that a check error ends the Workflow in phase `Failed`.

#### Scenario: The manifest validators accept the template
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` run
- **THEN** each command exits 0 for `k8s/devops/workflowtemplate-github-settings-drift.yaml`

#### Scenario: A live drift finding ends the Workflow Succeeded
- **WHEN** a run of CronWorkflow `devops/github-settings-drift` plans a stack whose live GitHub settings differ from the OpenTofu root, and `argo -n devops get <workflow> -o json` runs after the run ends
- **THEN** the Workflow phase is `Succeeded`, each `plan-stack(...)` node ends `Succeeded`, and the log of `main` holds the drift report of `devops tf drift` or the line `tofu plan stopped with exit code 2`

#### Scenario: A live check error ends the Workflow Failed
- **WHEN** a run of CronWorkflow `devops/github-settings-drift` has a `plan-stack(...)` container whose `devops tf drift` or `devops tf plan -detailed-exitcode` ends with exit code 1
- **THEN** the `plan-stack(...)` node ends `Failed`, the Workflow phase is `Failed`, and `GitHubSettingsDriftFailed` fires

## MODIFIED Requirements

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

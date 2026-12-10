# Spec Delta

## MODIFIED Requirements

### Requirement: Nightly Argo WorkflowTemplate and CronWorkflow for GitHub settings drift
`k8s/devops/` SHALL provide WorkflowTemplate and CronWorkflow `github-settings-drift`, listed in `k8s/devops/kustomization.yaml`. The WorkflowTemplate SHALL resolve the stacks with `devops tf drift-stacks --json`, run parallel stack checks with `automountServiceAccountToken: false` as ServiceAccount `github-settings-drift`, `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK=true`, `KUBE_IN_CLUSTER_CONFIG=true`, and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` only.

#### Scenario: Manifest validation passes and stacks resolve from config
- **WHEN** `kubeconform`, `kube-linter`, and `argo-lint` validate `k8s/devops/`
- **THEN** all validators pass with nested timeouts (`tofu` < step < `activeDeadlineSeconds`) and parallel steps over `tf/github/` stacks

## ADDED Requirements

### Requirement: The plan-stack container main mounts the token of its ServiceAccount
Template `plan-stack` SHALL define the projected volume `kube-api-access`, with the sources `serviceAccountToken` (`path: token`, `expirationSeconds: 3600`), ConfigMap `kube-root-ca.crt` (item `ca.crt`) and the downward API item `metadata.namespace`, and SHALL mount it read-only at `/var/run/secrets/kubernetes.io/serviceaccount` in container `main`. No other template SHALL hold the volume or the mount. Argo copies the mount into sidecar `wait` under `/mainctrfs`, and `wait` does not read it.

#### Scenario: The validators accept the template with its token volume
- **WHEN** `uv run devops k8s lint k8s/devops`, `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run on the tree that holds the projected volume `kube-api-access`
- **THEN** each command exits 0: kube-linter reports no finding on the render of `k8s/devops`, the render is valid against the schema of the CRD catalog, and the hook `argo-lint` reports `Passed`

#### Scenario: The live plan-stack pod holds the token of the ServiceAccount
- **WHEN** `kubectl -n devops get workflowtemplate github-settings-drift -o json | jq -e '.spec.automountServiceAccountToken == false and ([.spec.templates[] | select(.name == "plan-stack") | .volumes[]?.name] | index("kube-api-access") != null)'` exits 0, and an agent then runs `NAME=$(argo -n devops submit --from cronwf/github-settings-drift -o name)`, reads the pods of node `plan-stack(...)` with `kubectl -n devops get pods -l workflows.argoproj.io/workflow="$NAME" -o json` and streams `argo -n devops logs "$NAME" --follow` while the run continues, and then reads `argo -n devops get "$NAME" -o json`
- **THEN** the pod JSON holds `spec.automountServiceAccountToken` `false`; volume `kube-api-access` has the sources `serviceAccountToken`, `configMap` and `downwardAPI` in this order; `main` mounts `kube-api-access` at `/var/run/secrets/kubernetes.io/serviceaccount`; `wait` mounts `exec-sa-token` at `/var/run/secrets/kubernetes.io/serviceaccount` and `kube-api-access` only at `/mainctrfs/var/run/secrets/kubernetes.io/serviceaccount`; `init` mounts `exec-sa-token` at `/var/run/secrets/kubernetes.io/serviceaccount` and no `kube-api-access`; the log of `main` names no missing token file; and each node `plan-stack(...)` ends `Succeeded` or `Failed` with a real plan diff

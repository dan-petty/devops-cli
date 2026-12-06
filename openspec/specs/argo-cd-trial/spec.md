# argo-cd-trial Specification

## Purpose
Deploys transient trial workloads from internal Gitea branches into fenced cluster namespaces using Argo CD.

## Requirements

### Requirement: CLI commands for trial lifecycle
The CLI SHALL provide `devops argo cd trial start`, `end`, and `list`.

#### Scenario: Starting a trial application
- **WHEN** `devops argo cd trial start --branch feature --path k8s/devops` runs
- **THEN** it validates branch and path on Gitea, creates Namespace `trial-feature`, and applies Application `trial-feature`

#### Scenario: Ending a trial application
- **WHEN** `devops argo cd trial end trial-feature` runs
- **THEN** it runs `kubectl delete applications.argoproj.io/trial-feature -n argocd --ignore-not-found --wait=true --timeout=120s`, which waits for the removal of the Application, and then deletes Namespace `trial-feature`

#### Scenario: The wait for the removal fails
- **WHEN** kubectl exits with a code that is not 0 during `devops argo cd trial end`
- **THEN** the command exits 1 with the error text of kubectl and deletes no Namespace

#### Scenario: Listing trial applications
- **WHEN** `devops argo cd trial list` runs
- **THEN** it displays all Applications in project `trial` with branch, path, sync status, health, and age

### Requirement: Trial start and end resolve one context for Namespace and Application calls
`start_trial` and `end_trial` SHALL resolve the Kubernetes context once via `resolve_context(context)` when applying or deleting resources and pass that context to both the Namespace helpers and the Application calls, while `apply_trial_namespace` and `delete_trial_namespace` forward their `context` argument directly to `build_kubectl_cmd`.

#### Scenario: Configured k8s.context reaches both start and end calls
- **WHEN** `start_trial` or `end_trial` runs with `context=None` while `k8s.context` is set to `prod`
- **THEN** `resolve_context` is called once and all Namespace and Application calls receive `prod`

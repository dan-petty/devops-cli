# roadmap-resolve-schedule Specification

## Purpose

Scheduled Argo Workflows CronWorkflow, WorkflowTemplate, steward semaphore ConfigMap, and ConfigMap defaults for roadmap-resolve.

## Requirements

### Requirement: Resolve objects in the render
The kustomize render of `k8s/devops` SHALL hold a WorkflowTemplate and a CronWorkflow named `roadmap-resolve`.

#### Scenario: Render holds the resolve objects
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the kube-linter hook exits 0 and reports no finding for the rendered `roadmap-resolve` objects

### Requirement: CronWorkflow schedules and references resolve
The `roadmap-resolve` CronWorkflow SHALL set `spec.workflowSpec.workflowTemplateRef.name` to `roadmap-resolve`, `schedules` to `['15 */4 * * *']`, `timezone` to `UTC`, `concurrencyPolicy` to `Forbid`, and `startingDeadlineSeconds` to `3600`.

#### Scenario: CronWorkflow lints offline
- **WHEN** `argo lint --offline k8s/devops/cronworkflow-roadmap-resolve.yaml` runs
- **THEN** the command exits 0 with no error

### Requirement: Resolve template bounds, synchronizes, and retries
The `roadmap-resolve` WorkflowTemplate SHALL set `spec.activeDeadlineSeconds: 3600`, declare mutex `resolve` and semaphore `roadmap-limits/steward` (with `ConfigMap roadmap-limits` holding `steward: "1"` in the render), set `retryStrategy` with `limit: "3"` and `asInt(lastRetry.exitCode) == 75`, and pass args `roadmap`, `resolve`, `--plan`, `--limit`, `5`.

#### Scenario: Template synchronization and retry validate
- **WHEN** `kubectl kustomize k8s/devops` and `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` run
- **THEN** the render holds ConfigMap `roadmap-limits` (`steward: "1"`), the synchronization rules, retryStrategy, and plan-mode args

### Requirement: Resolve objects follow ADR 0022 and hold no App token
Both `roadmap-resolve` objects and `spec.podMetadata.labels` SHALL carry the four ADR 0022 labels, and the WorkflowTemplate SHALL set `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, and zero references to the GitHub App secret key in its main container.

#### Scenario: No GitHub App token in main container
- **WHEN** `kubectl kustomize k8s/devops` renders `WorkflowTemplate/roadmap-resolve`
- **THEN** its pod mounts `DEVOPS_CLI_AI_API_KEY` only, sets `automountServiceAccountToken: false`, and carries ADR 0022 labels

### Requirement: Resolve configuration keys hold plan defaults
`roadmap:` inside `devops-cli.yaml` of `ConfigMap devops-cli-config` (`configmap.yaml` and `configmap-sandbox.yaml`) SHALL define `resolve.mode: plan`, `resolve.repos` matching `service.repos`, and `resolve.limit: 5`.

#### Scenario: ConfigMap parity and loading pass
- **WHEN** `pytest tests/k8s/test_k8s_configmap.py` runs
- **THEN** `configmap.yaml` and `configmap-sandbox.yaml` remain credential-parity aligned and contain `roadmap.resolve`

### Requirement: Pending a person after the merge
The owner SHALL merge the pull request that sets the `steward` limit, and a person SHALL verify the first scheduled `roadmap-resolve` run in `plan` mode after the merge and comment its Workflow name and result lines on `#4809`.

#### Scenario: First scheduled run after merge
- **WHEN** the first scheduled `roadmap-resolve` run finishes after the merge
- **THEN** a person comments the Workflow name and result lines on `#4809`

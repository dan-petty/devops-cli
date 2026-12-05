# roadmap-split-schedule Specification

## Purpose

Scheduled Argo Workflows CronWorkflow and WorkflowTemplate for `roadmap-split` in `k8s/devops`.

## Requirements

### Requirement: Split objects render and pass cluster validation
The kustomize render of `k8s/devops` SHALL hold `WorkflowTemplate/roadmap-split` and `CronWorkflow/roadmap-split` and pass `devops k8s lint`, `kubeconform`, and server-side dry run.

#### Scenario: Render and validation pass
- **WHEN** `kubectl kustomize k8s/devops`, `uv run devops k8s lint k8s/devops`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, and `kubectl kustomize k8s/devops | kubectl apply --dry-run=server -f -` run
- **THEN** every command exits 0 and renders both `roadmap-split` resources cleanly

### Requirement: Split CronWorkflow schedules in UTC with Forbid policy
`CronWorkflow/roadmap-split` SHALL set `spec.workflowSpec.workflowTemplateRef.name` to `roadmap-split`, `schedules` to `["30 */6 * * *"]`, `timezone` to `UTC`, and `concurrencyPolicy` to `Forbid`.

#### Scenario: CronWorkflow matches schedule contract
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `cronworkflow-roadmap-split.yaml`
- **THEN** its schedule, timezone, concurrencyPolicy, and template reference pass

### Requirement: Split WorkflowTemplate synchronizes, bounds, and retries
`WorkflowTemplate/roadmap-split` SHALL declare mutex `split` and semaphore `roadmap-limits/steward`, set `activeDeadlineSeconds: 3000`, `podGC.strategy: OnWorkflowSuccess`, `ttlStrategy.secondsAfterCompletion: 3600`, and retry exit code 75 only.

#### Scenario: WorkflowTemplate synchronization and retry validate
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `workflowtemplate-roadmap-split.yaml`
- **THEN** the synchronization, deadline, podGC, TTL, and retry fields match

### Requirement: Split WorkflowTemplate isolates credentials and sets plan args
`WorkflowTemplate/roadmap-split` SHALL set `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, ConfigMap `devops-cli-config` at `/config`, ADR 0022 labels, args `["roadmap", "split", "--plan", "--limit", "2"]`, and only `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` secret keys.

#### Scenario: WorkflowTemplate credentials and args match
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `workflowtemplate-roadmap-split.yaml`
- **THEN** the labels, token settings, secret keys, and plan args match

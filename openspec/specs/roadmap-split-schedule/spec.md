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
`WorkflowTemplate/roadmap-split` SHALL set `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, ConfigMap `devops-cli-config` at `/config`, pod label `valkey-client: "true"` and ADR 0022 labels, args `["roadmap", "split", "--limit", "2", "--skip-if-paused"]`, `DEVOPS_CLI_VALKEY_PASSWORD` from Secret `devops-cli` (`key: VALKEY_SWEEP_PASSWORD`), and `DEVOPS_CLI_ROADMAP_STATE_USER: sweep` with key `sweep` of Secret `valkey-roadmap-auth`.

#### Scenario: WorkflowTemplate credentials and args match
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `workflowtemplate-roadmap-split.yaml`, and `uv run devops k8s lint k8s/devops` runs
- **THEN** the token settings, state user, secret keys (including `VALKEY_SWEEP_PASSWORD`), and args `["roadmap", "split", "--limit", "2", "--skip-if-paused"]` match without `--plan`, and the lint exits 0

#### Scenario: The pod labels hold the store label
- **WHEN** the same test reads `spec.podMetadata.labels`
- **THEN** the labels are `app.kubernetes.io/name: devops-cli-job`, `app.kubernetes.io/component: roadmap-split`, `app.kubernetes.io/part-of: devops-cli-stack`, `app.kubernetes.io/managed-by: roadmap-service` and `valkey-client: "true"`

### Requirement: Split runs cover each repository of the Service
`WorkflowTemplate/roadmap-split` SHALL pass no `--repo` and no `--plan`, so each run reads `roadmap.split.mode` and covers each repository of `service.repos` within `--limit 2`.

#### Scenario: The template arguments validate
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-split.yaml` and `git grep -n -- '--plan' k8s/devops/workflowtemplate-roadmap-split.yaml` run
- **THEN** `argo lint` exits 0, the grep prints nothing, and the args hold `--limit 2` and no `--repo`

### Requirement: Split row mode setting controls split execution
`RoadmapConfig` SHALL provide `roadmap.split.mode` with values `off`, `plan` and `on` and default `plan`. `devops roadmap split` SHALL read `roadmap.split.mode` when `--plan` is absent: `off` sends zero GitHub requests and exits 0, `plan` sends zero write requests, `on` writes, and `--plan` forces plan mode for every value.

#### Scenario: Settings validate split modes
- **WHEN** `uv run pytest tests/config/test_roadmap_split_settings.py` runs
- **THEN** default `plan` and values `off`, `plan` and `on` load, and an unknown value fails load

#### Scenario: Split command honors mode and plan override
- **WHEN** `uv run pytest tests/roadmap/split/test_roadmap_split.py -k "split_mode or split_plan_flag"` runs
- **THEN** `off` makes zero requests, `plan` and `--plan` make zero write requests, and `on` makes the expected write requests

### Requirement: ConfigMap sets roadmap.split.mode to plan
ConfigMap `devops-cli-config` (`k8s/devops/configmap.yaml`) SHALL set `roadmap.split.mode` to `plan`.

#### Scenario: ConfigMap split key validates
- **WHEN** `git grep -n -A1 '^      split:' k8s/devops/configmap.yaml` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` run
- **THEN** the grep prints `split:` and `mode: plan` and `kubeconform` exits 0

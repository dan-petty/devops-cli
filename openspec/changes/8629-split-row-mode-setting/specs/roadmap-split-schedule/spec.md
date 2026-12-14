## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Split WorkflowTemplate isolates credentials and sets plan args
`WorkflowTemplate/roadmap-split` SHALL set `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, ConfigMap `devops-cli-config` at `/config`, pod label `valkey-client: "true"` and ADR 0022 labels, args `["roadmap", "split", "--limit", "2", "--skip-if-paused"]`, and `DEVOPS_CLI_ROADMAP_STATE_USER: agent` with its password from Secret `valkey-roadmap-auth`.

#### Scenario: WorkflowTemplate credentials and args match
- **WHEN** `uv run pytest tests/commands/k8s/test_k8s_devops_stack.py` inspects `workflowtemplate-roadmap-split.yaml`
- **THEN** the token settings, state user, secret keys, and args `["roadmap", "split", "--limit", "2", "--skip-if-paused"]` match without `--plan`

#### Scenario: The pod labels hold the store label
- **WHEN** the same test reads `spec.podMetadata.labels`
- **THEN** the labels are `app.kubernetes.io/name: devops-cli-job`, `app.kubernetes.io/component: roadmap-split`, `app.kubernetes.io/part-of: devops-cli-stack`, `app.kubernetes.io/managed-by: roadmap-service` and `valkey-client: "true"`

### Requirement: Split runs cover each repository of the Service
`WorkflowTemplate/roadmap-split` SHALL pass no `--repo` and no `--plan`, so each run reads `roadmap.split.mode` and covers each repository of `service.repos` within `--limit 2`.

#### Scenario: The template arguments validate
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-split.yaml` and `git grep -n -- '--plan' k8s/devops/workflowtemplate-roadmap-split.yaml` run
- **THEN** `argo lint` exits 0, the grep prints nothing, and the args hold `--limit 2` and no `--repo`

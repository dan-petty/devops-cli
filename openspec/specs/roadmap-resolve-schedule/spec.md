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

### Requirement: Resolve template bounds, synchronizes, retries, and runs three phases
The `roadmap-resolve` WorkflowTemplate SHALL set `activeDeadlineSeconds: 3600`, mutex `resolve`, semaphore `roadmap-limits/steward`, and `retryStrategy` (`limit: "3"`, exit code 75, read from `lastRetry.exitCode` or, for the init container `prepare`, from `lastRetry.message`). It SHALL pass no `--plan` or `--limit` flag and SHALL run `prepare`, `agent`, and `publish` phases in order over an `emptyDir` (#7280, #8885, #10603).

#### Scenario: Template synchronization, phases, and retry validate
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run
- **THEN** each command exits 0 and reports no error for `k8s/devops/workflowtemplate-roadmap-resolve.yaml`

### Requirement: Resolve objects follow ADR 0022 and isolate credentials across phases
Both `roadmap-resolve` objects and `spec.podMetadata.labels` SHALL carry the ADR 0022 labels, `automountServiceAccountToken: false`, and `executor.serviceAccountName: argo-executor`. Only `prepare` and `publish` SHALL hold GitHub App and Valkey credentials; `agent` SHALL hold only `DEVOPS_CLI_AI_API_KEY` from `devops-jobs-llm-key` (#7280, ADR 0061).

#### Scenario: Agent container holds only DEVOPS_CLI_AI_API_KEY
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` run
- **THEN** each command exits 0, `agent` holds only `DEVOPS_CLI_AI_API_KEY` as its Secret reference, `prepare` and `publish` hold the App key and Valkey credentials, and `automountServiceAccountToken` is `false`

### Requirement: Resolve configuration keys hold plan defaults
`roadmap:` inside `devops-cli.yaml` of `ConfigMap devops-cli-config` (`configmap.yaml` and `configmap-sandbox.yaml`) SHALL define `resolve.mode: plan` and `resolve.limit: 5`, and SHALL hold no `resolve.repos` key.

#### Scenario: ConfigMap parity and loading pass
- **WHEN** `uv run python -c "import yaml, sys; paths=('k8s/devops/configmap.yaml','k8s/devops/configmap-sandbox.yaml'); c=[yaml.safe_load(yaml.safe_load(open(p))['data']['devops-cli.yaml'])['roadmap']['resolve'] for p in paths]; print([(x['mode'], x['limit'], 'repos' in x) for x in c]); sys.exit(0 if all(x['mode']=='plan' and x['limit']==5 and 'repos' not in x for x in c) else 1)"` runs
- **THEN** it prints `[('plan', 5, False), ('plan', 5, False)]` and exits 0, so each file holds `resolve.mode: plan` and `resolve.limit: 5` and no `resolve.repos` key

### Requirement: Pending a person after the merge
A person SHALL merge the pull request that delivers the three-phase resolve unit into `main`.

#### Scenario: Person merges the pull request
- **WHEN** the pull request that delivers this change is ready for review and passes all required checks
- **THEN** a person merges the pull request into `main`

### Requirement: Resolve runs cover each repository of the Service
`WorkflowTemplate/roadmap-resolve` SHALL pass no `--repo`, so each run covers each repository of `service.repos`, and SHALL divide `roadmap.resolve.limit` over the repositories from a rotating start so a repository with many eligible items cannot starve the others.

#### Scenario: The limit divides over the repositories
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_resolve.py -k "large_first or in_turn"` runs
- **THEN** the tests pass: with a limit of 5 and two repositories of 5 eligible items each, both repositories are read in one run, and with 3 repositories and a limit of 1, each repository is read over 3 runs

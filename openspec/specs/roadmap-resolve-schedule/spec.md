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
The `roadmap-resolve` WorkflowTemplate SHALL set `spec.activeDeadlineSeconds: 3600`, declare mutex `resolve` and semaphore `roadmap-limits/steward` (with `ConfigMap roadmap-limits` holding `steward: "1"` in the render), set `retryStrategy` with `limit: "3"` and `asInt(lastRetry.exitCode) == 75`, and pass args `roadmap`, `resolve`, `--plan` and no `--limit`, because the limit is `roadmap.resolve.limit` (#8885).

#### Scenario: Template synchronization and retry validate
- **WHEN** `kubectl kustomize k8s/devops` and `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` run
- **THEN** the render holds ConfigMap `roadmap-limits` (`steward: "1"`), the synchronization rules, retryStrategy, and plan-mode args with no `--limit`

### Requirement: Resolve objects follow ADR 0022 and hold no App token
Both `roadmap-resolve` objects and `spec.podMetadata.labels` SHALL carry the four ADR 0022 labels, and the WorkflowTemplate SHALL set `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, and zero references to the GitHub App secret key in its main container.

#### Scenario: No GitHub App token in main container
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` and `uv run python -c "import yaml, sys; d=yaml.safe_load(open('k8s/devops/workflowtemplate-roadmap-resolve.yaml')); c=d['spec']['templates'][0]['container']; names=[e['name'] for e in c['env']]; print(names); sys.exit(0 if 'DEVOPS_CLI_AI_API_KEY' in names and 'DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY' not in names and d['spec']['automountServiceAccountToken'] is False else 1)"` run
- **THEN** each command exits 0, the main container mounts `DEVOPS_CLI_AI_API_KEY` and no App key, `automountServiceAccountToken` is `false`, and the objects carry the ADR 0022 labels

### Requirement: Resolve configuration keys hold plan defaults
`roadmap:` inside `devops-cli.yaml` of `ConfigMap devops-cli-config` (`configmap.yaml` and `configmap-sandbox.yaml`) SHALL define `resolve.mode: plan` and `resolve.limit: 5`, and SHALL hold no `resolve.repos` key.

#### Scenario: ConfigMap parity and loading pass
- **WHEN** `uv run python -c "import yaml, sys; paths=('k8s/devops/configmap.yaml','k8s/devops/configmap-sandbox.yaml'); c=[yaml.safe_load(yaml.safe_load(open(p))['data']['devops-cli.yaml'])['roadmap']['resolve'] for p in paths]; print([(x['mode'], x['limit'], 'repos' in x) for x in c]); sys.exit(0 if all(x['mode']=='plan' and x['limit']==5 and 'repos' not in x for x in c) else 1)"` runs
- **THEN** it prints `[('plan', 5, False), ('plan', 5, False)]` and exits 0, so each file holds `resolve.mode: plan` and `resolve.limit: 5` and no `resolve.repos` key

### Requirement: Pending a person after the merge
The owner SHALL merge the pull request that sets the `steward` limit, and a person SHALL verify the first scheduled `roadmap-resolve` run in `plan` mode after the merge and comment its Workflow name and result lines on `#4809`.

#### Scenario: First scheduled run after merge
- **WHEN** the first scheduled `roadmap-resolve` run finishes after the merge
- **THEN** a person comments the Workflow name and result lines on `#4809`

### Requirement: The resolve template writes a read-only token in an init container
`WorkflowTemplate/roadmap-resolve` SHALL run an init container that holds the App key, runs `devops gh app-token --app service --write <path>`, and writes a token that asks only for `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` to an `emptyDir` named `token` that the main container mounts read-only.

#### Scenario: The init container and its volume validate
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, `uv run pre-commit run kube-linter --hook-stage manual --all-files`, and `uv run python -c "import yaml, sys; t=yaml.safe_load(open('k8s/devops/workflowtemplate-roadmap-resolve.yaml'))['spec']['templates'][0]; i=t['initContainers'][0]; print(i['args']); sys.exit(0 if 'app-token' in i['args'] and 'service' in i['args'] and any(v['name']=='token' for v in t['volumes']) else 1)"` run
- **THEN** each command exits 0 and the template holds one init container of `app-token --app service`, its `token` volume, and the read-only mount of the main container

### Requirement: The resolve main container reads the token file
The main container of `WorkflowTemplate/roadmap-resolve` SHALL set `DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE` to the path that the init container writes and SHALL hold no App key, so the process gives that token to its `gh` and `git` children.

#### Scenario: The token variable names the file of the init container
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` and `uv run python -c "import yaml, sys; t=yaml.safe_load(open('k8s/devops/workflowtemplate-roadmap-resolve.yaml'))['spec']['templates'][0]; c=t['container']; env={e['name']: e.get('value') for e in c['env']}; path=[m['mountPath'] for m in c['volumeMounts'] if m['name']=='token'][0]; print(env.get('DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE')); sys.exit(0 if env.get('DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE', '').startswith(path) and 'DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY' not in env else 1)"` run
- **THEN** each command exits 0, the variable names a path under the `token` mount, and the main container names no App key

### Requirement: Resolve runs cover each repository of the Service
`WorkflowTemplate/roadmap-resolve` SHALL pass no `--repo`, so each run covers each repository of `service.repos`, and SHALL give the main container a writable `tmp` volume for the clones. A run SHALL divide the limit over the repositories: it reads them from a start that moves one place for each run of the schedule, and each repository takes at most its share of what remains of the limit, so a repository with many eligible items cannot starve the others.

#### Scenario: The template arguments and the tmp volume validate
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` and `uv run python -c "import yaml, sys; t=yaml.safe_load(open('k8s/devops/workflowtemplate-roadmap-resolve.yaml'))['spec']['templates'][0]; a=t['container']['args']; m={x['name']: x['mountPath'] for x in t['container']['volumeMounts']}; print(a, m); sys.exit(0 if '--repo' not in a and m.get('tmp')=='/tmp' else 1)"` run
- **THEN** each command exits 0, the args hold no `--repo`, and the `tmp` volume is mounted at `/tmp`

#### Scenario: The limit divides over the repositories
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_resolve.py -k "large_first or in_turn"` runs
- **THEN** the tests pass: with a limit of 5 and two repositories of 5 eligible items each, both repositories are read in one run, and with 3 repositories and a limit of 1, each repository is read over 3 runs

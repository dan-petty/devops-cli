## MODIFIED Requirements

### Requirement: The Service submits implement Jobs for the disjoint items of one repository
The due table of the Service (`NO_MODEL_ROWS`) SHALL have a row `implement` after `metrics`, due every seven minutes and on a first run. It runs in the job clone. A round SHALL count the implement units (Argo Workflows and legacy runner Jobs) with the repository label that have not ended, against the setting `roadmap.implement.max_parallel_jobs`. It SHALL plan the Staged and Planned items of the default filter up to the free slots. It creates one Argo Workflow for each from WorkflowTemplate `roadmap-implement`, with a `spec` holding only `workflowTemplateRef` and `arguments`, in plan order. The Service SHALL run no step itself.

#### Scenario: A Staged low-effort P1 bug
- **WHEN** a round of the row runs on a Staged Ready P1 bug of low effort
- **THEN** the API receives one Workflow create referencing `roadmap-implement` and zero `batch/v1` Job creates, and a second round with the Workflow still running creates no second Workflow

#### Scenario: A running Job of another item
- **WHEN** an implement Workflow or Job of the repository has not ended and carries the item label of one item, a second Staged item is ready with a disjoint change set, and the setting is 2
- **THEN** the round creates one Workflow, for the second item

#### Scenario: The template is missing
- **WHEN** CronJob `devops-cli-runner` does not exist
- **THEN** the round still creates the implement Workflow referencing `roadmap-implement` because Workflow submission reads no CronJob template

#### Scenario: A Planned item
- **WHEN** the plan of a Ready P1 bug of low effort is on `origin/main` and its branch is gone
- **THEN** the round creates one Workflow referencing `roadmap-implement` with the parameters of that item

### Requirement: The Job gets the args of its item and a token for one repository
The Workflow SHALL pass the parameters `repo`, `repository`, `owner`, `name`, `lock`, `item`, `branch`, and `worktree` to WorkflowTemplate `roadmap-implement`, which invokes `roadmap implement --repo <repo> --item <number> --confirm --phase <step> --work /run/roadmap` and sets `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` to the repository on `prepare` and `publish`. The round SHALL record the name of the Workflow in `implement.job` and clear `implement.job_state` before it creates the Workflow.

#### Scenario: The Job is read
- **WHEN** a round created the Workflow for item 1 of `example/roadmap`
- **THEN** the Workflow `spec` holds only `workflowTemplateRef` (`roadmap-implement`) and `arguments`, the parameters hold `example/roadmap` and item 1, and the record of item 1 holds the Workflow's name and no `implement.job_state`

### Requirement: The Job is recorded before it is created
The round SHALL record the name of the Workflow in `implement.job` and clear `implement.job_digest` and `implement.job_state` before it creates the Workflow. A create that fails SHALL remove the record of the Workflow and release the service claim. So a Workflow that no record names does not exist, and an item whose Workflow dies early is reported and stopped.

#### Scenario: The order
- **WHEN** a round creates the Workflow for item 1
- **THEN** the record of item 1 holds the Workflow name when the API receives the create

#### Scenario: A refused create
- **WHEN** the API refuses the create
- **THEN** the round raises `ClusterJobError`, clears `implement.job`, and releases the service claim

## ADDED Requirements

### Requirement: The implement WorkflowTemplate splits phases into ordered step pods
WorkflowTemplate `roadmap-implement` SHALL run `prepare`, `agent`, and `publish` in order as separate step pods sharing one PersistentVolumeClaim (`volumeClaimTemplates`, `volumeClaimGC: OnWorkflowCompletion`), with per-step `retryStrategy` (`limit: "3"`, `expression: "asInt(lastRetry.exitCode) == 75"`), item mutex `item-<lock>-<item>`, semaphore `agent`, `automountServiceAccountToken: false`, `serviceAccountName: devops-cli`, and `executor.serviceAccountName: argo-executor`. Only `agent` SHALL read `DEVOPS_CLI_AI_API_KEY` from `devops-jobs-llm-key` and `agent` SHALL NOT mount `/run/roadmap/state`; `publish` SHALL mount `/run/roadmap` and `/run/roadmap/state` read-only.

#### Scenario: Manifest structure and secret split
- **WHEN** `k8s/devops/workflowtemplate-roadmap-implement.yaml` is loaded and checked against `kubeconform`, `kube-linter`, and `argo-lint`
- **THEN** all three checks pass, steps run in order `prepare` -> `agent` -> `publish`, `agent` holds only `devops-jobs-llm-key`, and `agent` omits the `state` volume mount

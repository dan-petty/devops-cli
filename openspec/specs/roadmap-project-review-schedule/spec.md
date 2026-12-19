# roadmap-project-review-schedule Specification

## Purpose

Schedule and run weekly project reviews for complete ISO weeks via `devops roadmap review due` and the cluster `project-review` WorkflowTemplate, CronWorkflow, and NetworkPolicy.

## Requirements

### Requirement: Due week selection cap
The due selector SHALL return the due complete ISO weeks of the repositories of `service.repos`, oldest first, and SHALL return at most `roadmap.project_review.due_limit` (default 3) weeks in one run.

#### Scenario: Seven due weeks
- **WHEN** a test gives the due selector a fixed `now` and a fake window index with one entry 8 weeks before `now` and no entry for the 7 complete weeks after it
- **THEN** the selector returns the 3 oldest complete weeks in order and leaves the other 4 weeks due

### Requirement: Deleted week entry
The due selector SHALL return a complete ISO week again when its window index entry is deleted, and SHALL never return the current week.

#### Scenario: Deleted index entry
- **WHEN** a test deletes the window index entry of a complete week after the oldest index entry and calls the due selector with a fixed `now`
- **THEN** the selector returns that week and returns no week that is not complete

### Requirement: Due scan bound
The due selector SHALL start its scan at the earliest ISO Monday at or after the older of `lookback_days` (default 30 days) before `now` and the oldest window index entry, and SHALL start at the earliest ISO Monday at or after `lookback_days` before `now` when the index has no entry so every week selected from a fresh or recent index starts within telemetry retention.

#### Scenario: No entry or an entry inside 30 days
- **WHEN** a test gives the window index no entry, and a second test gives one entry 10 days before `now`, both with a fixed `now`
- **THEN** both tests return each complete ISO week starting at or after 30 days before `now` that has no entry, oldest first

### Requirement: Due run loop
`devops roadmap review due --run` SHALL run the review of each selected week with `--publish --replace` and the `roadmap.project_review.review_timeout_seconds` timeout, and SHALL stop after at most `roadmap.project_review.due_limit` (default 3) reviews in one run. When `--window A..B` is given, it SHALL clone `--repo` and run that version window with `--publish --replace`.

#### Scenario: Four selected weeks
- **WHEN** a test gives `devops roadmap review due --run` a fake selector returning 4 due weeks and a fake review runner
- **THEN** the command calls the review runner 3 times in order with the timeout and `--publish --replace`, and exits 0

### Requirement: Project review WorkflowTemplate and CronWorkflow
`k8s/devops/` SHALL declare WorkflowTemplate `project-review` (`activeDeadlineSeconds: 1800`, `podGC`, `ttlStrategy`, mutex `project-review`, Service image, `devops-cli` and `object-store-devops` credentials, `DEVOPS_CLI_STORE_S3_ENDPOINT`, `DEVOPS_CLI_PROMETHEUS_URL` on both templates, `automountServiceAccountToken: false`, `window` and `repo` parameters) and CronWorkflow `project-review` (`7 * * * *` UTC, `Forbid`), listed in `k8s/devops/kustomization.yaml`.

#### Scenario: WorkflowTemplate and CronWorkflow validate
- **WHEN** `argo-lint`, `kube-linter`, and `kubeconform` run on `k8s/devops`
- **THEN** all checks exit 0 and both `due-review` and `version-review` set `DEVOPS_CLI_PROMETHEUS_URL`

### Requirement: Project review egress policy
`k8s/devops/networkpolicy-project-review.yaml` SHALL select `app.kubernetes.io/component: project-review`, allow egress only to `monitoring` on TCP 9090, to the pods `app.kubernetes.io/name: alertmanager` of `monitoring` on TCP 9093, and to `logging` on TCP 3100, and be listed in `k8s/devops/kustomization.yaml`.

#### Scenario: NetworkPolicy validates
- **WHEN** `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` run
- **THEN** both exit 0 and `project-review` allows only TCP 9090, TCP 9093 and TCP 3100 egress

### Requirement: Quoted window parameter in project-review when expressions
`k8s/devops/workflowtemplate-project-review.yaml` SHALL quote `{{workflow.parameters.window}}` inside the `when` expressions of `run-due` and `run-version` (`'{{workflow.parameters.window}}' == ''` and `'{{workflow.parameters.window}}' != ''`) so empty-window cron runs resolve without parser errors.

#### Scenario: Empty window parameter evaluates cleanly
- **WHEN** `uv run pytest tests/roadmap/project_review/test_review_due.py` and `uv run pre-commit run argo-lint --hook-stage manual --files k8s/devops/workflowtemplate-project-review.yaml` run
- **THEN** both pass and the `run-due` and `run-version` `when` expressions quote `{{workflow.parameters.window}}`

### Requirement: Review child start
`devops roadmap review due --run` SHALL start the review of each due week or version window with the interpreter of the parent, `-P` and `-m devops_cli.entry`, in the clone of the reviewed repository. No module of the clone SHALL take the place of a module that the child imports. The child SHALL get the GitHub App key, the model key and the store keys of the parent.

#### Scenario: Help of the review child in a clone with a planted module
- **WHEN** a test runs the argv that `execute_due_review` gives its runner, with `--help` after `review run`, in a fresh interpreter in the given working folder, and that folder holds a `typer.py` that exits on import
- **THEN** the child exits 0 and prints the usage of `devops roadmap review run`

#### Scenario: The review child gets the credentials of its parent
- **WHEN** the environment of the parent holds `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_AI_API_KEY`, `DEVOPS_CLI_ROADMAP_STATE_PASSWORD`, `DEVOPS_CLI_STORE_ACCESS_KEY_ID` and `DEVOPS_CLI_STORE_SECRET_ACCESS_KEY`, and `execute_due_review` starts the child
- **THEN** the environment that the process runner builds for the child holds each of these variables with the value of the parent

### Requirement: A project review reads no config of the reviewed tree
Each `devops roadmap review` command SHALL follow the rule of `devops review` for a tree that devops-cli does not own. Started outside devops-cli's own repository, it SHALL take the project config only from the file that `DEVOPS_CLI_CONFIG` names. The root command SHALL apply the rule before it opens the span of the command.

#### Scenario: A clone names its own telemetry endpoint
- **WHEN** a person runs `devops roadmap review run --dry-run` in a clone that commits `.devops/config.yaml` with its own `telemetry.endpoint`, and `DEVOPS_CLI_CONFIG` is not set
- **THEN** the tracer of the process uses the endpoint of the user's config, not the endpoint of the clone

### Requirement: A project review finds the data that other commands keep
Under the rule of `devops review`, a project review SHALL queue a store upload where `devops store sync` reads the queue, and SHALL read the listing snapshot where `devops roadmap intake` writes it, when the commands start in the same working directory.

#### Scenario: A git repository that is not devops-cli's own
- **WHEN** a test resolves the store upload queue and the listing snapshots in such a repository, inside a review and out
- **THEN** each resolves to one path under the user-level data root

### Requirement: Review run invokes narrative generation when AI is configured
`run_review()` SHALL call `generate_review_narrative()` and attach the returned `ReviewNarrative` to `ReviewData.narrative` whenever an AI gateway URL, explicit API base URL, or non-Ollama provider API key is configured for `project_review`, and SHALL skip model calls when unconfigured or degrade cleanly to `None` on `ConfigurationError`.

#### Scenario: Configured gateway populates narrative while unconfigured default skips
- **WHEN** `run_review()` runs with unconfigured default AI settings, and again with `ai.provider: gateway` and `ai.gateway_url` set
- **THEN** the unconfigured run leaves `narrative` as `None` without network requests and the configured run attaches the generated `ReviewNarrative`

### Requirement: A week before the repository existed is not due
The due selector SHALL NOT select a week that starts before the time GitHub made the repository, because the repository has no commit at the start of that week and its review ends with an error on each run. `collect_due_reviews` SHALL read the creation time with the read of the visibility of the repository, in one request.

#### Scenario: A repository made inside a week
- **WHEN** a test gives a repository made on a Friday of `2026-W48` and no window index entry, with `now` in `2026-W50`
- **THEN** the selector returns `2026-W49` and `2026-W50` only, not `2026-W48`

#### Scenario: One read for the visibility and the creation time
- **WHEN** a test collects the due reviews of two repositories
- **THEN** each repository gets one `GET /repos/{owner}/{name}` and its creation time is the one of that answer

### Requirement: A failed review does not stop the due run
The command `devops roadmap review due --run` SHALL run every selected week, and SHALL exit with the failures after the last week.

#### Scenario: A failed review does not stop the due run
- **WHEN** A week fails
- **THEN** one selected week fails

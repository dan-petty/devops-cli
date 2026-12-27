# rag-ingest Specification

## Purpose
Ingestion of managed repositories from `service.repos` into the Qdrant vector database, scoped filtering of private repositories, and the `devops ai rag ingest` command.

## Requirements

### Requirement: Default pass over service.repos
The command `devops ai rag ingest` SHALL run one ingestion pass over `service.repos` in configured order, one repository at a time.

#### Scenario: Two configured repositories
- **WHEN** `service.repos` lists repository A then repository B and a person runs `devops ai rag ingest` with no `--repo`
- **THEN** The pass indexes A before it starts B and exits 0

### Requirement: Repository selection
The `--repo <owner>/<name>` option SHALL run only the named repositories and MUST reject a value that is not in `service.repos` with a `ConfigurationError` before any request.

#### Scenario: Unknown repository
- **WHEN** A person runs `devops ai rag ingest --repo foo/bar` and `foo/bar` is not in `service.repos`
- **THEN** The command raises `ConfigurationError` naming `foo/bar` and makes no network request

### Requirement: Empty repository list
An empty `service.repos` SHALL fail with a `ConfigurationError` naming `service.repos` before any request or removed-repository cleanup.

#### Scenario: Empty service.repos
- **WHEN** `service.repos` is empty and a person runs `devops ai rag ingest`
- **THEN** The command raises `ConfigurationError` naming `service.repos` and deletes no point

### Requirement: Visibility read and payload updates
The visibility read SHALL use `run_gh`, public SHALL count as public, and any other value SHALL count as private. Each pass SHALL set `visibility` via `set_payload`, with a filter that matches only the points of the repository that do not hold the value. A failed write, of the visibility or of the stored state of the repository, SHALL raise `QdrantClientError` and fail the pass of that repository. The next pass SHALL try again.

#### Scenario: Visibility request and update
- **WHEN** a repository whose points hold `public` is read as private
- **THEN** the run updates the existing points with `visibility: private` via `set_payload`

#### Scenario: A pass that changes one file
- **WHEN** the points of a repository hold `public`, it is read as public, and one of its files changed
- **THEN** the pass indexes that file, and its `set_payload` changes no point

#### Scenario: A write that fails
- **WHEN** `update_points_visibility` calls a `set_payload` that fails with `QdrantClientError`
- **THEN** it raises that error, and it sends the write to the collection `devops_rag` only

#### Scenario: A repository that turned private and whose write fails
- **WHEN** the points of a repository hold `public`, GitHub reports the repository as private, and the `set_payload` call fails
- **THEN** the pass raises `RagIngestError` whose message names the repository and the failure, and the points still hold `public`. After the store recovers, the next pass sets each point to `private`

#### Scenario: A state write that fails
- **WHEN** the pass of a repository indexes its files and the metadata write that stores `head` and `branch` fails with `QdrantClientError`
- **THEN** `write_project_state` raises that error and the pass of that repository fails. The next pass finds no new `head` and compares the files again

### Requirement: A failed read of GitHub counts as private
A failed read of the repository from GitHub, and an answer that is no JSON, SHALL count as `private` and SHALL NOT fail the pass. A private repository then never reads as public.

#### Scenario: A read of GitHub that fails
- **WHEN** `gh api repos/owner/repo` exits with a status other than 0, or prints text that is no JSON
- **THEN** `read_repo_visibility` returns `private`, and the pass of that repository goes on with `private`

### Requirement: Removed repository cleanup
The pass SHALL delete the recorded state and then the points of each `owner/name` project that has a point or a recorded state and that `service.repos` does not list, and MUST touch no other project.

#### Scenario: Removed repository beside a workstation project
- **WHEN** the vector store holds points for `owner/gone`, `owner/kept`, and a workstation project, `service.repos` lists only `owner/kept`, and the pass runs with a new empty data folder
- **THEN** the pass deletes the points of `owner/gone` through `delete_points_by_project` in the collection and keeps every point of `owner/kept` and the workstation project

#### Scenario: Filtered pass keeps unconfigured subset out of deletion
- **WHEN** `service.repos` lists `owner/a` and `owner/b`, `--repo owner/a` filters the pass, and the store holds points for both
- **THEN** the pass deletes no points for `owner/b`

#### Scenario: A removed repository that comes back
- **WHEN** the cleanup removed `owner/gone`, and `service.repos` lists it again at the same head
- **THEN** the pass finds no recorded state and indexes the repository

#### Scenario: A removed repository with no point
- **WHEN** the metadata holds a state of `owner/gone`, the store holds no point of it, and `service.repos` does not list it
- **THEN** the cleanup removes that state

### Requirement: Data paths containment
The checkout and indexer cache SHALL sit under `repos/<owner>/<name>` in `data.rag_dir` and MUST be resolved with `safe_resolve_subpath`, and the pass SHALL write no `state.json`.

#### Scenario: Path containment
- **WHEN** the pass writes the checkout and cache for `owner/name`
- **THEN** each path is under `data.rag_dir/repos/owner/name`, no `state.json` exists there, and a traversal path is refused

### Requirement: Atomic state write
The pass SHALL record `head`, `branch`, `chunker_version` and `doc_class_version` in the metadata of the collection, as one object under the name of the project. It SHALL record them only after `index_workspace` returns. `index_workspace` SHALL remove the recorded state of each project that it scans before it stores a point. The pass SHALL NOT write `head` or `branch` onto a point.

#### Scenario: Failed run records no state
- **WHEN** the indexer raises an error after embedding part of a repository
- **THEN** no metadata write records the new `head` and the next run embeds the files that were not stored

#### Scenario: A pass records the head in the store
- **WHEN** `ingest_repository` indexes `owner/name` at head `abc123` with a new empty data folder
- **THEN** the metadata of the collection holds the key `owner/name` with `head` `abc123` and the version of the chunker, the keys of the other projects stay, and no `repos/owner/name/state.json` exists

#### Scenario: A refill that fails
- **WHEN** the points of a repository are gone, and the pass that indexes them again fails after one file
- **THEN** no `head` is recorded, and the next pass indexes the other files

#### Scenario: A head that comes back after a failed pass
- **WHEN** a pass for a new head stores the new points of a changed file and fails at the delete of the old ones, the remote branch goes back to the head before it, and the next pass runs in a new empty data folder
- **THEN** the next pass indexes the changed file again

### Requirement: Qdrant URL required
The command SHALL fail with a `ConfigurationError` naming `qdrant.url` before any request or clone when `qdrant.url` is unset, and MUST NOT use the localhost default.

#### Scenario: Unset Qdrant URL
- **WHEN** Neither the configuration file nor the environment sets `qdrant.url` and a person runs `devops ai rag ingest`
- **THEN** The command raises `ConfigurationError` naming `qdrant.url` and makes no clone or network request

### Requirement: Failed repository isolation
A failed repository SHALL log one ERROR record naming the repository, the head and the error, with a traceback except for `ConfigurationError`, and the pass MUST continue with the next repository and end with an error that names every failed repository and the reason of each failure. The pass MUST run the work of each repository inside `repo_scope` of that repository, so that a GitHub App with several owners selects the installation of the owner of that repository.

#### Scenario: One repository fails
- **WHEN** The first of two configured repositories fails with the reason "network down" and the second is valid
- **THEN** One ERROR names the first repository with a traceback, the second repository is indexed, and the command exits 1 with a message that holds "owner/bad: network down"

#### Scenario: Each repository is in scope
- **WHEN** The pass runs for the repositories `owner/one` and `other/two`
- **THEN** each GitHub and git call of a repository runs while that repository is the current repository

### Requirement: Run span and metric
Each repository's run SHALL be one `trace_span` and MUST count `devops_cli_rag_ingest_runs_total{repo,result}` in `GLOBAL_METRICS`. `result` SHALL be `success`, `error`, or `deadline` for a repository that waits for the next pass. A `deadline` run SHALL NOT set `devops_cli_rag_ingest_last_success_timestamp_seconds`, and SHALL log one warning with the repository and the count of files that are left.

#### Scenario: Metric labels
- **WHEN** A pass indexes one repository successfully and fails another
- **THEN** Two spans exist and `devops_cli_rag_ingest_runs_total` has `repo` and `result` labels with `success` and `error`

#### Scenario: A repository that waits for the next pass
- **WHEN** a pass stops in a repository with two files left
- **THEN** the counter has a sample with `result="deadline"` for it, and the warning names the repository and the count 2

### Requirement: Head check with ls-remote
The pass SHALL read the default branch and head with `git ls-remote --symref <remote> HEAD`, and MUST skip cloning and indexing when the stored head equals the remote head, the stored `chunker_version` and `doc_class_version` are not older than the current ones, and `points_intact` is true. A missing version SHALL count as 0. `points_intact` SHALL be false when a `head` is recorded, the data folder holds no count of the project and the store holds no point of it.

#### Scenario: Second run at the same head
- **WHEN** a second pass runs in a new empty data folder at the head recorded in the vector store and `points_intact` returns true
- **THEN** the pass makes no `git clone`, runs no `index_workspace`, and returns `IngestResult.skipped` as `True`

#### Scenario: Re-index when points are not intact
- **WHEN** a pass runs with stored head `abc123` and `points_intact` returns `False`
- **THEN** the pass clones and calls `index_workspace` with `force=True`

#### Scenario: Points that are gone in a new data folder
- **WHEN** a pass runs in a new empty data folder at the recorded head, and the store holds no point of the repository
- **THEN** the pass indexes the repository again

#### Scenario: The same head after a new chunker version
- **WHEN** the version of the chunker goes up, or the stored state holds no version, and two passes run at the recorded head
- **THEN** the first pass embeds each file once, and the second returns `IngestResult.skipped` as `True`

#### Scenario: The same head in an earlier release
- **WHEN** a pass of a release with an earlier chunker version runs at the head that a later version recorded
- **THEN** the pass returns `IngestResult.skipped` as `True`

### Requirement: Archived Decisions and Rejected alternatives sections are indexed as doc class decision
The indexer SHALL give the class `decision` to each chunk of `openspec/changes/archive/<change>/design.md` or `proposal.md` whose `section_path` has a level-2 heading `Decisions` or `Rejected alternatives`, in upper or lower case. Subsections SHALL count. Each other chunk SHALL keep the class of its file. Each decision chunk SHALL keep `default_excluded` as `true`.

#### Scenario: An archived design
- **WHEN** a repository holds `openspec/changes/archive/2026-01-01-1-example/design.md` with the headings `## Context`, `## Decisions`, `### 1. One`, `## Rejected Alternatives` and `## Risks`
- **THEN** the chunks of `Decisions`, `1. One` and `Rejected Alternatives` have the class `decision`, the chunks of `Context` and `Risks` have the class `record`, and all of them have `default_excluded` as `true`

#### Scenario: The design of an active change
- **WHEN** the same file is in `openspec/changes/2-example/`
- **THEN** each of its chunks has the class `record`

### Requirement: A pass labels the stored points after a new class rule
When the stored `doc_class_version` is older than the one of the release, the pass SHALL write the class of the release on each point of the repository that holds another class. The write SHALL change the payload only, with no embedding and no new point. The pass SHALL record the version after the last write. A write that fails SHALL fail the pass of that repository.

#### Scenario: The first pass after the release
- **WHEN** the head did not change, and the points of an archived design hold the class `record` of an earlier release
- **THEN** the pass sends one payload write for the points of the decision sections and no embedding request, no other point changes, and the next pass returns `IngestResult.skipped` as `True`

#### Scenario: A write stops midway
- **WHEN** the second of two label writes fails
- **THEN** the pass of the repository fails and records no `doc_class_version`, and the next pass writes the labels that are left

#### Scenario: A dry run
- **WHEN** a person runs `devops ai rag ingest --repo org/repo-a --dry-run`
- **THEN** the plan names the read of the stored classes and the payload write of `org/repo-a`, and no request is sent

### Requirement: Shallow single-branch checkout
The pass SHALL keep a shallow, single-branch checkout at `repos/<owner>/<name>/tree` and MUST use `git clone --depth 1 --single-branch --no-tags` on the first run and `git fetch --depth 1 origin <branch>` then `git checkout --detach FETCH_HEAD` later.

#### Scenario: First and later checkout
- **WHEN** A repository has no checkout, and then its default branch moves
- **THEN** The first run makes a depth-1 single-branch clone and the later run fetches depth 1 and checks out `FETCH_HEAD` detached

### Requirement: Qdrant Secret scoped to the ingest pods
The stack SHALL reference the Qdrant credential Secret from the ingest WorkflowTemplate only.

#### Scenario: Secret references of the stack
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops`
- **THEN** only the ingest WorkflowTemplate names the Qdrant Secret and both checks exit 0

### Requirement: Network policy selects only the ingest pods
The stack MUST select only the ingest pods for traffic to Qdrant on port 6333, on egress from the ingest pods and on ingress to Qdrant.

#### Scenario: Pod selectors of the Qdrant rules
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops` and `kubectl -n devops get networkpolicy -o yaml` inspects Qdrant rules
- **THEN** both Qdrant egress and ingress rules select only the ingest pods and TCP port 6333

### Requirement: One ingest run at a time
The ingest WorkflowTemplate MUST hold the global `rag-ingest` mutex in the list `spec.synchronization.mutexes`, and MUST NOT set `synchronization.mutex` or `synchronization.semaphore`, which the Argo Workflows controller v4 does not read. The CronWorkflow MUST set `concurrencyPolicy: Forbid`.

#### Scenario: Overlap is impossible
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the check passes, and it prints no finding for WorkflowTemplate `devops/rag-ingest` or CronWorkflow `devops/rag-ingest`

#### Scenario: The render holds the mutexes
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** WorkflowTemplate `rag-ingest` holds `synchronization.mutexes: [{name: rag-ingest}]` and no `synchronization.mutex`, and CronWorkflow `rag-ingest` holds `concurrencyPolicy: Forbid`

### Requirement: One embedding request at a time
The settings that the ingest pod loads from its variables and its mounted configuration MUST hold `ai.gateway_concurrency.embedding` at 1.

#### Scenario: Embedding concurrency of the template
- **WHEN** `uv run pytest -n 0 tests/k8s/test_manifest_variables.py -k one_embedding_request` loads the settings from the plain variables of WorkflowTemplate `rag-ingest` and the ConfigMaps that it mounts
- **THEN** `ai.gateway_concurrency` is `{"embedding": 1}`

### Requirement: Lag alert
The stack MUST ship a `RagIngestBehind` alert on the ingest freshness metric.

#### Scenario: Alert rule present
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml` and `promtool test rules` runs `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml`
- **THEN** `RagIngestBehind` validates and fires after 30 minutes without a success

### Requirement: Stack command renders the resources
`devops k8s deploy-stack --stack all` MUST render the ingest WorkflowTemplate and the CronWorkflow.

#### Scenario: Rendered stack
- **WHEN** `uv run devops k8s deploy-stack --stack all --dry-run` renders the devops stack
- **THEN** the rendered plan includes the ingest WorkflowTemplate and CronWorkflow in namespace `devops`

### Requirement: The pass names each project owner/name
`devops ai rag ingest` SHALL name the project of every point that it writes `owner/name`, from the repository list and never from the name of the directory that the command runs in.

#### Scenario: The pass runs outside the checkout
- **WHEN** The pass indexes the repository owner/name while the directory that it runs in holds another name
- **THEN** Each written point carries owner/name in its project name and no point carries the directory name.

### Requirement: The ingest template takes its OTLP endpoint from the ConfigMap
The rag-ingest WorkflowTemplate SHALL set no `OTEL_EXPORTER_OTLP_ENDPOINT`, because its mounted ConfigMap names `telemetry.endpoint`.

#### Scenario: The template names no endpoint variable
- **WHEN** a person runs `kubectl kustomize k8s/devops` and reads WorkflowTemplate `rag-ingest`
- **THEN** its environment holds no `OTEL_EXPORTER_OTLP_ENDPOINT`, and its config volume names `devops-cli-config`, which holds `telemetry.endpoint`

### Requirement: The ingest executor has its own account
The ingest WorkflowTemplate SHALL set `spec.executor.serviceAccountName: argo-executor`, so the executor writes the task results with its own token. The pod SHALL keep the account `devops-cli`, which mounts no token.

#### Scenario: The render holds the executor account
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** WorkflowTemplate `rag-ingest` holds `executor.serviceAccountName: argo-executor` and `serviceAccountName: devops-cli`

### Requirement: The ingest step retries exit 75 only
The template `ingest` of the ingest WorkflowTemplate MUST set a `retryStrategy` with `limit: "3"`, `expression: "asInt(lastRetry.exitCode) == 75"` and a `backoff` of `duration: "30s"`, `factor: "2"` and `maxDuration: "10m"`, so only exit 75 retries, at most three times, after a wait of 30 s, 1 min and 2 min.

#### Scenario: The render holds the retry rule
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the template `ingest` of WorkflowTemplate `rag-ingest` holds `retryStrategy.limit: "3"`, `retryStrategy.expression: asInt(lastRetry.exitCode) == 75` and `retryStrategy.backoff.duration: 30s`

### Requirement: The lag alert fires on a missing freshness series
The `RagIngestBehind` alert MUST fire with no `repo` label when Prometheus holds no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour, as before the first ingest run that reports a success. Its annotations MUST name the repository when the alert has a `repo` label, and MUST say that the last hour holds no sample of the series when it has none.

#### Scenario: No freshness series
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with no series of the freshness metric
- **THEN** `RagIngestBehind` fires with no `repo` label, and its description says that Prometheus has no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour

#### Scenario: Samples only older than the lookback
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose samples are all older than one hour
- **THEN** `RagIngestBehind` fires with no `repo` label, and its description says that Prometheus has no sample of `devops_cli_rag_ingest_last_success_timestamp_seconds` in the last hour

#### Scenario: Stale success of a repository
- **WHEN** `promtool test rules` evaluates the group with a freshness series of one repository that is older than 1,800 seconds
- **THEN** `RagIngestBehind` fires with the `repo` label of that repository

#### Scenario: Recent success
- **WHEN** `promtool test rules` evaluates the group with a freshness series that each run moves to the time of its evaluation
- **THEN** `RagIngestBehind` does not fire

### Requirement: A pass exits 75 only when each failed repository failed transiently
`devops ai rag ingest` SHALL exit 75 (`CONST_EXIT_TEMPFAIL`) when each failed repository of the pass failed with a typed transient error. It SHALL exit 1 when one or more failed repositories failed with another error. The requirement "The typed transient errors of a pass" lists them.

#### Scenario: A repository fails with a GitHub answer that cannot be read
- **WHEN** the token request of one repository raises `GitHubUnreadError` and a second repository is valid
- **THEN** the pass indexes the second repository and raises `RagIngestError` with exit code 75, and its message names the first repository

#### Scenario: A transient fault and a configuration fault in one pass
- **WHEN** one repository fails with a transient `EmbeddingsError` and a second repository fails with `ConfigurationError`
- **THEN** the pass raises `RagIngestError` with exit code 1

#### Scenario: The embedding endpoint is down
- **WHEN** the first batch of an index run fails both tries with a transient embedding error
- **THEN** the run stops with `EmbeddingsError` that has exit code 75

#### Scenario: A Qdrant write that fails
- **WHEN** the only repository of the pass fails with a `QdrantClientError` whose cause is a cut connection or an answer of HTTP 408, 429, 500, 502, 503 or 504
- **THEN** the pass raises `RagIngestError` with exit code 75

#### Scenario: A Qdrant refusal
- **WHEN** the only repository of the pass fails with a `QdrantClientError` that has no cause, or whose cause is an answer of HTTP 400 or 401
- **THEN** the pass raises `RagIngestError` with exit code 1

### Requirement: The typed transient errors of a pass
A typed transient error of a pass SHALL be an `EmbeddingsError` with `is_transient` set, a `GitHubUnreadError` or a `GitHubRateLimitError`. It SHALL also be a `QdrantClientError` whose cause is a transient failure. Examples are a cut connection, or an answer of HTTP 408, 429, 500, 502, 503 or 504 after the retries of the client.

#### Scenario: A Qdrant refusal is no transient error
- **WHEN** the only repository of the pass fails with a `QdrantClientError` that has no cause
- **THEN** the pass raises `RagIngestError` with exit code 1

### Requirement: A payload write raises a typed error on every failure
`QdrantClient.set_payload` and `QdrantClient.update_collection_metadata` SHALL raise on every failure, and so SHALL `update_points_visibility` and `write_project_state`. An HTTP 404 SHALL give `QdrantCollectionNotFoundError`, decided on the status code. Each other failure SHALL give `QdrantClientError`, whatever the text of the answer says. An answer with the status `wait_timeout` is a transient failure, and the client SHALL send the write again.

#### Scenario: A missing collection
- **WHEN** `set_payload` or `update_collection_metadata` runs against `serving_qdrant()` that answers HTTP 404
- **THEN** it raises `QdrantCollectionNotFoundError` that holds the collection name

#### Scenario: Another status with the same words
- **WHEN** Qdrant answers a `set_payload` call with HTTP 400, 401, 403 or 500 and a body that says "Not found" and "404"
- **THEN** it raises `QdrantClientError` and the error is no `QdrantCollectionNotFoundError`

#### Scenario: A payload write that Qdrant has not finished
- **WHEN** Qdrant answers a `set_payload` call with HTTP 200 and the status `wait_timeout`, and answers the next one with `completed`
- **THEN** the call returns after the second answer. With `wait_timeout` on each of the 3 attempts, it raises `QdrantClientError`

#### Scenario: The writes of a pass
- **WHEN** `set_payload` fails during `update_points_visibility`, and `update_collection_metadata` fails during `write_project_state`
- **THEN** each function raises the error of the failure

### Requirement: A failed read of the project state fails the pass
`read_project_state` SHALL raise `QdrantClientError` when Qdrant fails the read. A collection that does not exist and a project with no recorded state SHALL give an empty state. A failed read SHALL fail the pass of that repository, and the pass SHALL exit 75 when the cause is transient. A failed read SHALL NOT read as a project with no recorded state.

#### Scenario: A read that fails
- **WHEN** the read of the state of a repository fails with an HTTP 500 `QdrantClientError`, and GitHub reports the repository as private
- **THEN** the pass raises `RagIngestError` with exit code 1 that names the repository, and the pass indexes no file of that repository

#### Scenario: A read that fails with a transient cause
- **WHEN** the read of the state of the only repository fails with `QdrantClientError` whose cause is an answer of HTTP 503
- **THEN** the pass raises `RagIngestError` with exit code 75

#### Scenario: A collection or a project that the store does not hold
- **WHEN** `read_project_state` reads a collection that does not exist, and then a collection whose metadata holds no key of the project
- **THEN** each call returns an empty state and raises no error

### Requirement: The project names that the pass reads have an explicit limit
`WorkspaceIndexer.list_project_names` SHALL ask the facet request for 10,000 names. It SHALL log a warning when the answer holds as many names as the limit, because the list can be cut.

#### Scenario: The limit of the request
- **WHEN** `list_project_names` runs against `serving_qdrant()`
- **THEN** the facet request holds the limit 10,000

#### Scenario: A list that reaches the limit
- **WHEN** the facet request answers with as many names as the limit
- **THEN** `list_project_names` returns those names, and the log holds a warning that names the limit

### Requirement: A failed delete of the points keeps the checkout of a removed repository
The cleanup of a removed repository SHALL raise the error of `delete_points_by_project` when the store fails the delete, and SHALL NOT remove the local checkout of that repository. The pass SHALL fail with that error after each configured repository got its turn, with exit 75 for a transient cause and exit 1 otherwise. A later pass SHALL delete the points and then the checkout.

#### Scenario: The store fails the delete
- **WHEN** `delete_points_by_project` raises `QdrantClientError` during the cleanup of a repository that `service.repos` no longer lists
- **THEN** the cleanup raises that error, and the checkout folder `repos/<owner>/<name>` of that repository stays on disk

#### Scenario: A pass whose cleanup fails
- **WHEN** the pass runs while `service.repos` no longer lists `owner/gone`, the store holds points of `owner/gone`, and the delete of those points raises `QdrantClientError`
- **THEN** `run_ingest_pass` indexes `owner/kept`, then raises `RagIngestError` with exit 75 when the cause of the error is transient and exit 1 otherwise, and the checkout folder of `owner/gone` stays on disk

### Requirement: Each pass repairs a wrong visibility
A pass SHALL give each point of its repository the visibility that it reads, also when the pass before it stopped midway, when an index run stored another visibility, and when the head did not change. A pass and an index run of the same project are not serialized. An index run that stores points after the rewrite of a pass can leave them with another visibility, and the first pass that starts after that run ends SHALL repair them.

#### Scenario: A rewrite that stops midway before the repository flips back
- **WHEN** the points of a repository hold `private`, a pass reads it as public and its `set_payload` fails after it changed one point, and the next pass reads it as private at the same head
- **THEN** the next pass sets that point to `private`

#### Scenario: Points of a pass that failed
- **WHEN** a pass stores a public point of a new repository and then fails, and the next pass reads the repository as private
- **THEN** the next pass sets that point to `private`

#### Scenario: An index run with another visibility
- **WHEN** the points of `owner/repo` hold `private`, and `index_workspace` stores a changed file of `owner/repo` with `visibility` `public`
- **THEN** the next ingest pass that reads it as private sets each point to `private`

#### Scenario: An index run during a pass
- **WHEN** a pass reads `owner/repo` as private, and `index_workspace` stores a file of `owner/repo` with `visibility` `public` after the rewrite of that pass
- **THEN** that pass can end with a public point, and the next pass that reads it as private sets each point to `private`, also at the same head

### Requirement: The rag-ingest CronWorkflow holds the three-minute schedule
The CronWorkflow `rag-ingest` MUST hold the cron expression `*/3 * * * *` in the list `spec.schedules`, and MUST NOT set `spec.schedule`, which the Argo Workflows controller v4 refuses with `SpecError`.

#### Scenario: The rendered CronWorkflow holds the schedule
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** CronWorkflow `rag-ingest` holds `schedules: ["*/3 * * * *"]` and no `schedule`

#### Scenario: A Workflow of the CronWorkflow succeeds
- **WHEN** a person runs `kubectl -n devops get workflow -l workflows.argoproj.io/cron-workflow=rag-ingest -o jsonpath='{.items[*].status.phase}'` after Argo CD syncs Application `devops` and one Workflow of `cronwf/rag-ingest` ends
- **THEN** the command prints `Succeeded`

### Requirement: The engine of the scheduled ingest waits on the embedding rate limit
`devops ai rag ingest` SHALL resolve its embedding engine with `wait_for_rate_limit`, in the pass over `service.repos` and in the pass of one repository. `devops ai rag index` SHALL keep the default of no wait.

#### Scenario: The engines of ingest and index
- **WHEN** a test builds the embedding engine that the ingest pass resolves and the embedding engine that `devops ai rag index` resolves from the same settings
- **THEN** the engine of the ingest pass has `wait_for_rate_limit` true and the engine of `devops ai rag index` has `wait_for_rate_limit` false

#### Scenario: A pass of one repository
- **WHEN** a test calls the ingestion of one repository with no indexer of its own
- **THEN** the engine that the call resolves has `wait_for_rate_limit` true

#### Scenario: A person indexes a folder at the limit
- **WHEN** a test runs `devops ai rag index` for a folder of one file, and the fake gateway answers HTTP 429 with `Retry-After: 60` to the two embedding POSTs of the batch
- **THEN** the command exits 75 after two POSTs, and `ClockFake` records no wait of 60 s

### Requirement: An ingest waits the gateway limit and embeds in the same pass
When the gateway answers an embedding batch POST of the ingest with HTTP 429, the engine SHALL wait the `Retry-After` delay, or one 60 s window when the reply gives none, and send the batch again in the same pass, within a 300 s reply budget and at most five requests. These limits SHALL apply to each of the two attempts of a batch. When the limit ends within them, the pass SHALL end with exit 0 and embed each file. When it lasts longer, the pass SHALL exit 75.

#### Scenario: Two 429 answers in a row
- **WHEN** a test runs `devops ai rag ingest` for a repository of three one-chunk files, and the fake gateway answers HTTP 200 to the dimension probe POST (`input: ["probe"]`), HTTP 429 with `Retry-After: 60` to the first two embedding POSTs of the batch and HTTP 200 to the third
- **THEN** the command exits 0, the three embedding POSTs of the batch each hold the same three texts, `ClockFake` records two waits of 60 s, and the index holds one point for each of the three files

### Requirement: A down gateway stops the ingest after three failed batches in a row
The wait of the ingest SHALL change only the retried status 429, the 60 s wait for a reply with no `Retry-After`, the 300 s reply budget and the attempts of the transport, which are five: a batch whose gateway answers HTTP 503 SHALL fail each attempt after one POST. The run SHALL stop when three batches in a row fail each attempt with a transient error, and the pass SHALL exit 75.

#### Scenario: The gateway answers 503 after the first batch
- **WHEN** a test runs `devops ai rag ingest` for a repository of 160 one-chunk files with `ai.gateway_concurrency.embedding` at 1, and the fake gateway answers HTTP 200 to the dimension probe POST and to the one embedding POST of the first batch, and HTTP 503 to each later embedding POST of a batch
- **THEN** the command exits 75, the pass sends 7 embedding POSTs of batches, and the index holds the points of the 32 files of the first batch only

### Requirement: The comments and the alert row state the ingest wait
The comment on the batch attempts in `src/devops_cli/ai/rag/indexer.py`, the comment on the wait setting in `src/devops_cli/ai/rag/embeddings.py` and the `RagIngestBehind` row of `k8s/README.md` SHALL state that the scheduled ingest waits on the embedding request limit, and that manual `devops ai rag index` keeps the default of no wait.

#### Scenario: The validators of the comments and the row
- **WHEN** `uv run pre-commit run ruff-check --all-files` and `uv run pre-commit run rumdl-check --all-files` run after the change
- **THEN** both commands exit 0, and the two comments and the row each name the wait of the scheduled ingest and the default of no wait for manual `devops ai rag index`

### Requirement: The lag alert fires 30 minutes after the last success
The `RagIngestBehind` rule SHALL read `devops_cli_rag_ingest_last_success_timestamp_seconds` with a lookback of one day for each repository, and of one hour for the alert with no `repo` label. A repository whose last success is older than 1,800 seconds SHALL fire with its `repo` label, also when Prometheus holds no sample in the last 5 minutes. A pass takes one repository after the other, and the files of a merge take 3 to 10 minutes, so the rule SHALL NOT fire at a shorter gap.

#### Scenario: A success 1,800 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last success is 1,800 seconds before the evaluation
- **THEN** `RagIngestBehind` does not fire, and it fires with the `repo` label of that repository one minute later

#### Scenario: A stale series with a success 1,650 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last sample is stale and whose last success is 1,650 seconds before the evaluation
- **THEN** `RagIngestBehind` does not fire

#### Scenario: A stale series with a success 2,200 seconds old
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with a series whose last sample is stale and whose last success is 2,200 seconds before the evaluation
- **THEN** `RagIngestBehind` fires with the `repo` label of that repository

#### Scenario: A repository that stays late
- **WHEN** `promtool test rules` evaluates the group `rag-ingest` with one repository whose last success is 23 hours and 55 minutes old, and another one with a success in each 5 minutes
- **THEN** `RagIngestBehind` fires for the first repository only, and it fires for none of them 10 minutes later

### Requirement: A pass ends before the deadline of its pod
`devops ai rag ingest` SHALL work for 90 % of the time until `ARGO_DEADLINE` and SHALL start no new batch after that. With no `ARGO_DEADLINE`, or with its zero time, the pass SHALL have no end. A repository that is not finished SHALL keep its stored files and get no recorded head. Each later repository SHALL still get its visibility and the check of its head. The command SHALL exit 0 when no repository failed.

#### Scenario: A pass runs out of time in the first repository
- **WHEN** the time ends after the first of three files of `owner/long`, `owner/same` did not change, and `owner/new` has a new head
- **THEN** the store holds one file of `owner/long`, no head is recorded for it, `owner/same` is a success, no file of `owner/new` is read, and the next pass embeds the files that are left

#### Scenario: A batch failed before the stop
- **WHEN** a batch of a repository failed and the time then ends
- **THEN** the pass of that repository fails with an error that names the file

#### Scenario: A retry has less time
- **WHEN** Argo starts a pod whose `ARGO_DEADLINE` is 8 minutes away
- **THEN** the pass starts no new batch after 7 minutes and 12 seconds

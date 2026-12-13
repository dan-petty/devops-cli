## MODIFIED Requirements

### Requirement: Visibility read and payload updates
The visibility read SHALL use `run_gh`, public SHALL count as public, and any other value SHALL count as private. If the visibility differs from the recorded value, the run SHALL rewrite `visibility` on the existing points of the collection via `set_payload`. A failed write, of the visibility or of the stored state of the repository, SHALL raise `QdrantClientError` and fail the pass of that repository. A point that keeps `public` is visible to every task. The next pass SHALL try again.

#### Scenario: Visibility request and update
- **WHEN** A repository recorded public is read as private
- **THEN** The run updates the existing points with `visibility: private` via `set_payload`

#### Scenario: A write that fails
- **WHEN** `update_points_visibility` calls a `set_payload` that fails with `QdrantClientError`
- **THEN** it raises that error, and it sends the write to the collection `devops_rag` only

#### Scenario: A repository that turned private and whose write fails
- **WHEN** the points of a repository hold `public`, GitHub reports the repository as private, and the `set_payload` call fails
- **THEN** the pass raises `RagIngestError` whose message names the repository and the failure, and the points still hold `public`. After the store recovers, the next pass sets each point to `private`

#### Scenario: A state write that fails
- **WHEN** the pass of a repository indexes its files and the `set_payload` call that stores `head`, `branch` and `visibility` fails with `QdrantClientError`
- **THEN** `write_project_state` raises that error and the pass of that repository fails. The next pass reads the recorded visibility again and rewrites it

### Requirement: A failed read of GitHub counts as private
A failed read of the repository from GitHub, and an answer that is no JSON, SHALL count as `private` and SHALL NOT fail the pass. A private repository then never reads as public.

#### Scenario: A read of GitHub that fails
- **WHEN** `gh api repos/owner/repo` exits with a status other than 0, or prints text that is no JSON
- **THEN** `read_repo_visibility` returns `private`, and the pass of that repository goes on with `private`

### Requirement: Removed repository cleanup
The pass SHALL delete the points of each `owner/name` project held in the vector store that `service.repos` does not list, and MUST touch no other project.

#### Scenario: Removed repository beside a workstation project
- **WHEN** the vector store holds points for `owner/gone`, `owner/kept`, and a workstation project, `service.repos` lists only `owner/kept`, and the pass runs with a new empty data folder
- **THEN** the pass deletes the points of `owner/gone` through `delete_points_by_project` in the collection and keeps every point of `owner/kept` and the workstation project

#### Scenario: Filtered pass keeps unconfigured subset out of deletion
- **WHEN** `service.repos` lists `owner/a` and `owner/b`, `--repo owner/a` filters the pass, and the store holds points for both
- **THEN** the pass deletes no points for `owner/b`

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
- **WHEN** the only repository of the pass fails with a `QdrantClientError` whose cause is a cut connection or an answer of HTTP 429, 502, 503 or 504
- **THEN** the pass raises `RagIngestError` with exit code 75

#### Scenario: A Qdrant refusal
- **WHEN** the only repository of the pass fails with a `QdrantClientError` that has no cause, or whose cause is an answer of HTTP 400, 401 or 500
- **THEN** the pass raises `RagIngestError` with exit code 1

## ADDED Requirements

### Requirement: The typed transient errors of a pass
A typed transient error of a pass SHALL be an `EmbeddingsError` with `is_transient` set, a `GitHubUnreadError` or a `GitHubRateLimitError`. It SHALL also be a `QdrantClientError` whose cause is a transient failure. Examples are a cut connection, or an answer of HTTP 429, 502, 503 or 504 after the retries of the client.

#### Scenario: A Qdrant refusal is no transient error
- **WHEN** the only repository of the pass fails with a `QdrantClientError` that has no cause
- **THEN** the pass raises `RagIngestError` with exit code 1

### Requirement: A payload write raises a typed error on every failure
`QdrantClient.set_payload` SHALL raise on every failure. An HTTP 404 SHALL give `QdrantCollectionNotFoundError`, decided on the status code. Each other failure SHALL give `QdrantClientError`, whatever the text of the answer says. `update_points_visibility` and `write_project_state` SHALL raise these errors, and no failed write SHALL return a value.

#### Scenario: A missing collection
- **WHEN** `set_payload` runs against `serving_qdrant()` that answers HTTP 404
- **THEN** it raises `QdrantCollectionNotFoundError` that holds the collection name

#### Scenario: Another status with the same words
- **WHEN** Qdrant answers a `set_payload` call with HTTP 400, 401, 403 or 500 and a body that says "Not found" and "404"
- **THEN** it raises `QdrantClientError` and the error is no `QdrantCollectionNotFoundError`

#### Scenario: The writes of a pass
- **WHEN** `set_payload` fails during `update_points_visibility`, and then during `write_project_state`
- **THEN** each function raises the error of the failure

### Requirement: A failed read of the project state fails the pass
`read_project_state` SHALL raise `QdrantClientError` when Qdrant fails the read. A collection that does not exist and a project with no point SHALL give an empty state. A failed read SHALL fail the pass of that repository, and the pass SHALL exit 75 when the cause is transient. A failed read SHALL NOT read as a project with no recorded visibility.

#### Scenario: A read that fails
- **WHEN** the read of the state of a repository fails with an HTTP 500 `QdrantClientError`, and GitHub reports the repository as private
- **THEN** the pass raises `RagIngestError` with exit code 1 that names the repository, and the pass indexes no file of that repository

#### Scenario: A read that fails with a transient cause
- **WHEN** the read of the state of the only repository fails with `QdrantClientError` whose cause is an answer of HTTP 503
- **THEN** the pass raises `RagIngestError` with exit code 75

#### Scenario: A collection or a project that the store does not hold
- **WHEN** `read_project_state` reads a collection that does not exist, and then a collection that holds no point of the project
- **THEN** each call returns an empty state and raises no error

### Requirement: The project names that the pass reads have an explicit limit
`WorkspaceIndexer.list_project_names` SHALL ask the facet request for 10,000 names. It SHALL log a warning when the answer holds as many names as the limit, because the list can be cut.

#### Scenario: The limit of the request
- **WHEN** `list_project_names` runs against `serving_qdrant()`
- **THEN** the facet request holds the limit 10,000

#### Scenario: A list that reaches the limit
- **WHEN** the facet request answers with as many names as the limit
- **THEN** `list_project_names` returns those names, and the log holds a warning that names the limit

## REMOVED Requirements

### Requirement: Unscoped search filter on private visibility
**Reason**: The requirement "A search sees the public points and the points of the task repository" of `rag-access-scope` replaces it. A search that names a project reads the public points of that project and the private points of the task repository only.

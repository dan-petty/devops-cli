## MODIFIED Requirements

### Requirement: Visibility read and payload updates
The visibility read SHALL use `run_gh`, public SHALL count as public, and any other value SHALL count as private. If the visibility differs from the recorded value, the run SHALL rewrite `visibility` on the existing points of the collection via `set_payload`. A failed write, of the visibility or of the stored state of the repository, SHALL raise `QdrantClientError` and fail the pass of that repository, because a point that keeps `public` is visible to every task. The next pass SHALL try again.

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

### Requirement: Removed repository cleanup
The pass SHALL delete the points of each `owner/name` project held in the vector store that `service.repos` does not list, and MUST touch no other project.

#### Scenario: Removed repository beside a workstation project
- **WHEN** the vector store holds points for `owner/gone`, `owner/kept`, and a workstation project, `service.repos` lists only `owner/kept`, and the pass runs with a new empty data folder
- **THEN** the pass deletes the points of `owner/gone` through `delete_points_by_project` in the collection and keeps every point of `owner/kept` and the workstation project

#### Scenario: Filtered pass keeps unconfigured subset out of deletion
- **WHEN** `service.repos` lists `owner/a` and `owner/b`, `--repo owner/a` filters the pass, and the store holds points for both
- **THEN** the pass deletes no points for `owner/b`

### Requirement: A pass exits 75 only when each failed repository failed transiently
`devops ai rag ingest` SHALL exit 75 (`CONST_EXIT_TEMPFAIL`) when each failed repository of the pass failed with a typed transient error, and SHALL exit 1 when one or more failed repositories failed with another error. A typed transient error is an `EmbeddingsError` with `is_transient` set, a `QdrantClientError` whose cause is a transient failure (a cut connection, or an answer of HTTP 429, 502, 503 or 504 after the retries of the client), a `GitHubUnreadError` or a `GitHubRateLimitError`.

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
- **WHEN** the only repository of the pass fails with a `QdrantClientError` whose cause is an answer of HTTP 429, 502, 503 or 504, or a connection that is cut
- **THEN** the pass raises `RagIngestError` with exit code 75

#### Scenario: A Qdrant refusal
- **WHEN** the only repository of the pass fails with a `QdrantClientError` whose cause is an answer of HTTP 400, 401 or 500, or with a `QdrantClientError` that has no cause
- **THEN** the pass raises `RagIngestError` with exit code 1

## REMOVED Requirements

### Requirement: Unscoped search filter on private visibility
**Reason**: The requirement "A search sees the public points and the points of the task repository" of `rag-access-scope` replaces it. A search that names a project reads the public points of that project and the private points of the task repository only.

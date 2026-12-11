## MODIFIED Requirements

### Requirement: The ingest step retries exit 75 only
The template `ingest` of the ingest WorkflowTemplate MUST set a `retryStrategy` with `limit: "3"`, `expression: "asInt(lastRetry.exitCode) == 75"` and a `backoff` of `duration: "30s"`, `factor: "2"` and `maxDuration: "10m"`, so only exit 75 retries, at most three times, after a wait of 30 s, 1 min and 2 min.

#### Scenario: The render holds the retry rule
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the template `ingest` of WorkflowTemplate `rag-ingest` holds `retryStrategy.limit: "3"`, `retryStrategy.expression: asInt(lastRetry.exitCode) == 75` and `retryStrategy.backoff.duration: 30s`

### Requirement: Failed repository isolation
A failed repository SHALL log one ERROR record naming the repository, the head and the error, with a traceback except for `ConfigurationError`, and the pass MUST continue with the next repository and end with an error that names every failed repository and the reason of each failure. The pass MUST run the work of each repository inside `repo_scope` of that repository, so that a GitHub App with several owners selects the installation of the owner of that repository.

#### Scenario: One repository fails
- **WHEN** The first of two configured repositories fails with the reason "network down" and the second is valid
- **THEN** One ERROR names the first repository with a traceback, the second repository is indexed, and the command exits 1 with a message that holds "owner/bad: network down"

#### Scenario: Each repository is in scope
- **WHEN** The pass runs for the repositories `owner/one` and `other/two`
- **THEN** each GitHub and git call of a repository runs while that repository is the current repository

## ADDED Requirements

### Requirement: A pass exits 75 only when each failed repository failed transiently
`devops ai rag ingest` SHALL exit 75 (`CONST_EXIT_TEMPFAIL`) when each failed repository of the pass failed with a typed transient error, and SHALL exit 1 when one or more failed repositories failed with another error. A typed transient error is an `EmbeddingsError` with `is_transient` set, a `GitHubUnreadError` or a `GitHubRateLimitError`.

#### Scenario: A repository fails with a GitHub answer that cannot be read
- **WHEN** the token request of one repository raises `GitHubUnreadError` and a second repository is valid
- **THEN** the pass indexes the second repository and raises `RagIngestError` with exit code 75, and its message names the first repository

#### Scenario: A transient fault and a configuration fault in one pass
- **WHEN** one repository fails with a transient `EmbeddingsError` and a second repository fails with `ConfigurationError`
- **THEN** the pass raises `RagIngestError` with exit code 1

#### Scenario: The embedding endpoint is down
- **WHEN** the first batch of an index run fails both tries with a transient embedding error
- **THEN** the run stops with `EmbeddingsError` that has exit code 75

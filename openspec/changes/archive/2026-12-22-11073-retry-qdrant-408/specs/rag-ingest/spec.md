## MODIFIED Requirements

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

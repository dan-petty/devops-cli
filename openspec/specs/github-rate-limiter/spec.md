# github-rate-limiter Specification

## Purpose

Guard persisted GitHub rate-limiter quota ledgers and lock-protected state files with singleton `FileLock` locks that fail closed with `GitHubOperationError`.

## Requirements

### Requirement: Ledger lock uses FileLock
`GitHubRateLimiter` SHALL guard each ledger read, update, and write with a singleton `FileLock` on `<ledger>.lock` (`nullcontext` when unpersisted).

#### Scenario: Ledger lock path
- **WHEN** a test constructs a `GitHubRateLimiter` with a ledger path
- **THEN** `_ledger_lock` is a singleton `FileLock` on `<ledger>.lock`

### Requirement: Throttle record merges disk state
`record_throttle` SHALL sync from disk, add the throttle under lock, and write the merged ledger to disk.

#### Scenario: Stale limiter records a throttle
- **WHEN** a first limiter records a throttle and a stale second limiter on the same ledger records another throttle
- **THEN** disk keeps both throttle records and merged request counts

### Requirement: Lock and ledger failures raise GitHubOperationError
Failures taking `_ledger_lock` or writing in `save_disk_quota` SHALL raise `GitHubOperationError` carrying the failing path in `details`.

#### Scenario: Blocked ledger lock or directory ledger path
- **WHEN** the ledger parent is a file during `acquire`/`update_quota`, or `save_disk_quota` writes to a directory
- **THEN** `GitHubOperationError` is raised with the `.lock` or ledger path in `details`

### Requirement: All four lock wrappers use FileLock
`github/rate_limiter.py`, `sandbox/registry.py`, `ai/review/adjudication.py`, and `security/mypy.py` SHALL use `filelock.FileLock` and import no `fcntl`.

#### Scenario: No fcntl imports and concurrent verdicts succeed
- **WHEN** `test_verdicts_given_at_once_on_one_session_all_land` runs and the four modules are checked
- **THEN** none imports `fcntl` and concurrent verdicts all land safely

### Requirement: The session paces a GraphQL request by its operation
The GitHub session SHALL pace a GraphQL request as a read when the operation that its body names is a query, and as a write when that operation is a mutation. A body with no document, with a document that does not parse, or with more than one operation and no operation name SHALL count as a write. A read SHALL take no place in the write-request windows of the installation.

#### Scenario: A query and a mutation of the session
- **WHEN** a test sends a GraphQL query and a GraphQL mutation through the session
- **THEN** the limiter paces the query with `is_mutation` false and the mutation with `is_mutation` true

#### Scenario: A body that names no operation
- **WHEN** a test sends a GraphQL request whose document does not parse, or whose body has no document
- **THEN** the limiter paces the request with `is_mutation` true

## ADDED Requirements

### Requirement: A job proposal measures only the hashes that the user sweep reads
A proposal with origin `job` SHALL measure with `MEMORY USAGE` only the pending job hash and the deny hash of the owner scope, and those two hashes and the job digest hash of each repository of `service.repos` and of its own scope. Its `total` sum SHALL be the sum of those hashes, and the fill guard of `INFO` SHALL bound the store.

#### Scenario: The measured hashes of a job proposal
- **WHEN** a test records the `MEMORY USAGE` pipeline of a job proposal for one repository of `service.repos` and for one repository that `service.repos` does not list
- **THEN** the pipeline holds `roadmap:v1:brain-pending-job:<repo>`, the deny hash and the job digest hash of each repository, and it holds no key of `roadmap:v1:brain-entries`, `roadmap:v1:brain-pending-ws` or `roadmap:v1:brain-pending-curator` for the owner scope or for a repository

#### Scenario: A job pending byte cap
- **WHEN** a test sets `DEVOPS_CLI_ROADMAP_BRAIN_PENDING_JOB_SCOPE_BYTES_MAX` to a value that one job proposal of a repository fits and two of them do not, and submits one in `run-1` and a second in `run-2` of that repository
- **THEN** the second proposal gives `refused_cap` with the reason `pending_scope_bytes`

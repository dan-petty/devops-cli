# roadmap-run-records Specification

## Purpose

The record of each Job that the roadmap Service creates, kept in `valkey-roadmap` for 30 days, so a person and a dashboard can see what ran, for how long, at what cost and why it stopped (ADR 0029, #4589).

## Requirements

### Requirement: Start record of each Service Job
The launch seam SHALL write `roadmap:v1:run:<owner>/<name>:<uid>` for each Job that it creates, with the run id, the repository, the Job name, the row, the item, the start time and the deadline, and SHALL add the run to the indexes `runs:<owner>/<name>`, `runs:<owner>/<name>:item-<n>` and `runs:all` with the start time as score.

#### Scenario: A created Job gets a record
- **WHEN** the API server answers the create with uid `8f3c`
- **THEN** the record of `8f3c` holds the start fields, and each index holds the run with the start time as score

### Requirement: Counts in the termination message
The last container of a Job whose agent phase ran SHALL write the requests, input tokens, output tokens, tool calls, stop reason and limit as a JSON termination message of less than 4,096 bytes, with no other field.

#### Scenario: A publish phase reports the counts
- **WHEN** `publish` runs after an agent phase that stopped at the request limit
- **THEN** the message holds the counts and `limit` is `max_requests`

### Requirement: End record
The `recover` row of a repository SHALL write, for its records and for those of each repository that `service.repos` does not name, the end time, the Job state and the counts into each record whose Job ended, only the end time and the state when the message holds no run counts, and `gone` for a record whose Job is absent.

#### Scenario: A finished, a failed and an absent Job
- **WHEN** a round reads a finished Job with counts, a failed Job with no message and a record with no Job
- **THEN** the first record holds the counts, the second holds no counts, and the third holds `gone` true

### Requirement: Retention and failure of a run record
Each write SHALL set a TTL of 2,592,000 seconds on the record and on each index and SHALL remove the index members older than 30 days. A failed write MUST log one warning and MUST NOT fail a Job create or a Service step.

#### Scenario: Valkey does not answer
- **WHEN** the write of a start record fails
- **THEN** the Job is created and the log holds one warning

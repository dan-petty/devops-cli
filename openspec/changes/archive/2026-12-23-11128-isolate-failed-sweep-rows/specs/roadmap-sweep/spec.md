## Purpose
How one run of `devops roadmap sweep` or `devops roadmap metrics` treats a failed part, and which clone of a repository the sweep, the metrics job and the cleanup of an absent repository use.

## ADDED Requirements

### Requirement: A failed part does not stop the other parts of a run
`devops roadmap sweep` SHALL log the error of a failed row with the row and its repository, and SHALL then run the other due rows of each repository. It SHALL do the same for a repository that it cannot open. `devops roadmap metrics` SHALL do the same for each status page and for the metrics of each repository. A run with a failed part SHALL end with status 1 and name each failed part.

#### Scenario: One row of the first repository fails
- **WHEN** a sweep has two repositories with three due rows each, and the second row of the first repository raises an error
- **THEN** the other five rows run, the log names the failed row and its repository, and the command ends with status 1

#### Scenario: The GitHub status page does not answer
- **WHEN** the read of the GitHub status page fails in `devops roadmap metrics`
- **THEN** the run reads the Cloudflare page and collects the metrics of each repository, and the command ends with status 1

### Requirement: Two errors end a run at once
This requirement applies to `devops roadmap sweep` and `devops roadmap metrics`. When a part ends because GitHub refuses the identity, the run SHALL start no other part. When a part ends with `SharedStateUnavailableError`, the run SHALL start no other part and SHALL end with status 75. That is also true when a `RoadmapRunError` holds that error.

#### Scenario: Valkey does not answer in a row
- **WHEN** a row of the first repository raises `SharedStateUnavailableError` inside `run_due_jobs`
- **THEN** no other row of the sweep starts, and the command ends with status 75

#### Scenario: GitHub refuses the identity
- **WHEN** a row raises `GitHubUnauthenticatedError`
- **THEN** no other row of the sweep starts, and the command ends with status 1

### Requirement: The log names the part that ended a run
When one of these two errors ends a run, the log SHALL name the part that ended it and the repository of that part.

#### Scenario: A row ends the sweep
- **WHEN** the row `implement` of a repository raises `GitHubUnauthenticatedError`
- **THEN** one log line names the row `implement` and that repository, before the command ends

### Requirement: The metrics job does not record these two errors as a failed read
The read of the inbox, the read of the traffic and the read of the item ages of a repository SHALL raise each `GitHubUnauthenticatedError` and `SharedStateUnavailableError` that they get. They SHALL NOT log one of these errors as a failed read and go on.

#### Scenario: Valkey does not answer in the metrics of a repository
- **WHEN** the read of the inbox, of the traffic or of the item ages of the first repository raises `SharedStateUnavailableError`
- **THEN** the metrics of no other repository start, and `devops roadmap metrics` ends with status 75

### Requirement: A row does not record these two errors as a failed item
A row that writes its items through `write_each`, and the row `open`, SHALL end at once when GitHub refuses the identity. They SHALL also end at once with `SharedStateUnavailableError`. Such a row SHALL NOT record the error as the failure of one item.

#### Scenario: Valkey does not answer in the write of one item
- **WHEN** the Status sync of a row has two items to write, and the record lock gets no answer in the first write
- **THEN** the second item gets no write, no other row of the sweep starts, and the command ends with status 75

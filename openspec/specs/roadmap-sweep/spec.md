# roadmap-sweep Specification

## Purpose

How one run of `devops roadmap sweep` or `devops roadmap metrics` treats a failed part, and which clone of a repository the sweep, the metrics job and the cleanup of an absent repository use.

## Requirements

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

### Requirement: One clone of a repository serves the sweep, the metrics job and the cleanup
`ensure_checkout`, `devops roadmap metrics` and `cleanup_absent_repositories` SHALL get the clone folder of a repository from `repo_clone_path`: `roadmap/<owner>/<name>/clone` in the data folder, with the owner and the name in lower case.

#### Scenario: The metrics after a sweep
- **WHEN** a sweep clones `Example/Roadmap`, which has two release tags, and `devops roadmap metrics` then runs on the same data folder
- **THEN** `devops_cli_project_commits` has one point for each of the two tags

#### Scenario: The cleanup after a sweep
- **WHEN** a sweep cloned `Example/Roadmap`, and `cleanup_absent_repositories` finds that repository absent for 8 days
- **THEN** it deletes the clone that the sweep made, and keeps the clone of each other repository

### Requirement: The metrics job writes no ref of the shared clone
`devops roadmap metrics` SHALL run no `git fetch` in the clone of a repository, because a sweep can fetch in that clone at the same time. The check for items that wait behind the stage or implement limit SHALL read the branches that the last fetch left in the clone.

#### Scenario: The branches moved since the sweep
- **WHEN** a Staged item and a Ready item are due, `main` and the staged branch moved on `origin` since the sweep, and `devops roadmap metrics` runs
- **THEN** `devops_cli_roadmap_stalled_items` has its points, and each ref of the clone is as the sweep left it

### Requirement: Metrics with no clone fail
The metrics of a repository SHALL fail with an error that names the repository and the folder when the folder holds no clone. They SHALL send no gauge for that repository.

#### Scenario: No sweep made a clone
- **WHEN** `devops roadmap metrics` runs on a data folder with no clone
- **THEN** the log names the repository and the folder, no `devops_cli_project_stars` point arrives, and the command ends with status 1

### Requirement: The cleanup needs a repository list
`cleanup_absent_repositories` SHALL change no key and no clone when its list of configured repositories is empty or holds a name that is no repository.

#### Scenario: An empty list
- **WHEN** `cleanup_absent_repositories` gets an empty list, and a repository has a waiting key of 8 days
- **THEN** each key and the clone of that repository stay

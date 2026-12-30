## ADDED Requirements

### Requirement: A sweep that only a transient fault failed is tried again
`devops roadmap sweep` SHALL end with status 75 when each error of each failed part is an `is_transient_fault`, such as a GitHub answer of HTTP 503 that stays after the retries, so the WorkflowTemplate `roadmap-sweep` runs it again. The other due rows SHALL still run first. A sweep with one part that failed for another reason, or that lost its lock, SHALL end with status 1. `devops roadmap metrics` SHALL keep status 1.

#### Scenario: GitHub answers one repository with 503
- **WHEN** a sweep has two repositories, and GitHub answers each request for the first one with HTTP 503
- **THEN** each due row of both repositories starts, and the command ends with status 75

#### Scenario: One row has a defect
- **WHEN** GitHub answers the first repository with HTTP 503, and a row of the second repository raises a `ValueError`
- **THEN** the command ends with status 1

## MODIFIED Requirements

### Requirement: A failed part does not stop the other parts of a run
`devops roadmap sweep` SHALL log the error of a failed row with the row and its repository, and SHALL then run the other due rows of each repository. It SHALL do the same for a repository that it cannot open. `devops roadmap metrics` SHALL do the same for each status page and for the metrics of each repository. A run with a failed part SHALL name each failed part and end with status 1, or with status 75 when only a transient fault failed a sweep.

#### Scenario: One row of the first repository fails
- **WHEN** a sweep has two repositories with three due rows each, and the second row of the first repository raises an error
- **THEN** the other five rows run, the log names the failed row and its repository, and the command ends with status 1

#### Scenario: The GitHub status page does not answer
- **WHEN** the read of the GitHub status page fails in `devops roadmap metrics`
- **THEN** the run reads the Cloudflare page and collects the metrics of each repository, and the command ends with status 1

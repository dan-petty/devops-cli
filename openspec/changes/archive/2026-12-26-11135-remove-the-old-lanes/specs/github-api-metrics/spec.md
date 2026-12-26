## RENAMED Requirements

- FROM: `### Requirement: No request of a Service round counts as other`
- TO: `### Requirement: No request of a sweep counts as other`

## MODIFIED Requirements

### Requirement: Each paced GitHub request names its repository and job row
Each count of `devops_cli_github_requests_total` SHALL carry the labels `repo`, the repository whose work sent the request, and `row`, the job row or the loop that sent it. A sweep's own request SHALL name the row `sweep`. A request outside any scope SHALL name `other` for both labels. A request of the GitHub session SHALL count under the repository and the row of the thread that sent it.

#### Scenario: A comment of a job row
- **WHEN** `run_gh` sends `gh api -X POST repos/octo/repo/issues/7/comments` in the scope of the repository `octo/repo` and the row `refine`
- **THEN** `devops_cli_github_requests_total` has one point with `resource` `core`, `method` `POST`, `repo` `octo/repo` and `row` `refine`

#### Scenario: A request outside a worker
- **WHEN** `run_gh` sends the same comment outside any scope
- **THEN** the point has `repo` `other` and `row` `other`

#### Scenario: A request of the GitHub session
- **WHEN** the GitHub session sends `PATCH /repos/octo/repo/issues/7` in the scope of the repository `octo/repo` and the row `intake`
- **THEN** `devops_cli_github_requests_total` has one point with `method` `PATCH`, `repo` `octo/repo` and `row` `intake`

#### Scenario: A sweep runs a row
- **WHEN** `devops roadmap sweep` runs the row `cleanup` for the repository `example-org/repo1`
- **THEN** the sweep's own requests name `example-org/repo1` and the row `sweep`, and the row's requests name `example-org/repo1` and the row `cleanup`

#### Scenario: The metrics command reads two repositories
- **WHEN** `devops roadmap metrics` runs with `example/first` and `example/second` in `service.repos`
- **THEN** each request for `example/first` has `repo` `example/first` and `row` `metrics`, and each request for `example/second` has `repo` `example/second` and `row` `metrics`

### Requirement: No request of a sweep counts as other
Every request that `devops roadmap sweep` sends SHALL name a row other than `other`. The ast-grep rule `github-request-scope-row` SHALL fail on a call of `request_scope` in `src/` that names no `row`.

#### Scenario: A sweep of each repository
- **WHEN** a test runs `devops roadmap sweep` with the row `cleanup` and two repositories
- **THEN** each request names one of the two repositories and the row `cleanup` or `sweep`

#### Scenario: A scope with no row
- **WHEN** ast-grep scans `with request_scope(repo=repo):` in a file under `src/`
- **THEN** the rule `github-request-scope-row` reports it

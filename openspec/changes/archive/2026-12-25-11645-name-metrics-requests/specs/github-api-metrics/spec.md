## MODIFIED Requirements

### Requirement: Each paced GitHub request names its repository and job row
Each count of `devops_cli_github_requests_total` SHALL carry the labels `repo`, the repository whose work sent the request, and `row`, the job row or the loop that sent it. A round's own request SHALL name its loop: `poll`, or `webhook` when a trigger of the round is a webhook delivery. A request outside any scope SHALL name `other` for both labels. A request of the GitHub session SHALL count under the repository and the row of the thread that sent it.

#### Scenario: A comment of a job row
- **WHEN** `run_gh` sends `gh api -X POST repos/octo/repo/issues/7/comments` in the scope of the repository `octo/repo` and the row `refine`
- **THEN** `devops_cli_github_requests_total` has one point with `resource` `core`, `method` `POST`, `repo` `octo/repo` and `row` `refine`

#### Scenario: A request outside a worker
- **WHEN** `run_gh` sends the same comment outside any scope
- **THEN** the point has `repo` `other` and `row` `other`

#### Scenario: A request of the GitHub session
- **WHEN** the GitHub session sends `PATCH /repos/octo/repo/issues/7` in the scope of the repository `octo/repo` and the row `intake`
- **THEN** `devops_cli_github_requests_total` has one point with `method` `PATCH`, `repo` `octo/repo` and `row` `intake`

#### Scenario: A round of a Service worker
- **WHEN** a worker of the repository `example-org/repo1` runs a round for a webhook delivery with the rows `intake` and `refine`
- **THEN** the round's own requests name `example-org/repo1` and the row `webhook`, and each row's requests name `example-org/repo1` and that row

#### Scenario: A round of a poll
- **WHEN** the same worker runs a round for a poll
- **THEN** the round's own requests name the row `poll`

#### Scenario: A webhook joins a pending poll
- **WHEN** a webhook delivery arrives while a poll waits in the queue of the lane
- **THEN** the round of both triggers names the row `webhook`

#### Scenario: The metrics command reads two repositories
- **WHEN** `devops roadmap metrics` runs with `example/first` and `example/second` in `service.repos`
- **THEN** each request for `example/first` has `repo` `example/first` and `row` `metrics`, and each request for `example/second` has `repo` `example/second` and `row` `metrics`

### Requirement: Each pod command that sends GitHub requests enters a scope
A test SHALL walk each `devops` command that a container of a pod template in `k8s/devops/` starts, and SHALL fail for a command whose code reaches no `request_scope(repo=..., row=...)` call unless a table in the test names the command with its reason.

#### Scenario: A pod command with no scope
- **WHEN** a pod template in `k8s/devops/` starts a `devops` command whose code reaches no `request_scope` naming `repo` and `row`, and the table does not name the command
- **THEN** `tests/k8s/test_pod_command_request_scope.py` fails and names the command and its manifest

#### Scenario: The commands of the pod templates of the repository
- **WHEN** the test walks the pod templates of `k8s/devops/`, and `uv run devops k8s lint k8s/devops` runs
- **THEN** each of the 33 commands is either one of the 19 that reach a `request_scope` call naming `repo` and `row` with the row of the test's table, or one of the 14 that the table names with a reason, and both commands pass

### Requirement: Cluster documentation names the requests that count as other
`docs/CLUSTER.md` SHALL state which GitHub requests count as `repo="other"` and which count as `row="other"`.

#### Scenario: A reader finds the requests that count as other
- **WHEN** a test reads the paragraph of `docs/CLUSTER.md` about `devops_cli_github_requests_total`
- **THEN** the paragraph states that a value that no scope names is `other`, and names `devops roadmap brain daily`, `devops roadmap eval funnel`, `devops infra drift`, `devops research sweep`, `devops mcp serve` and `devops serve` as commands whose requests count as `other`

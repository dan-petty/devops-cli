# github-api-metrics Specification

## Purpose
The metrics that devops-cli sends about its requests to GitHub: the requests by rate-limit resource, the throttles and their wait, and the GraphQL points, and the row of the devops-cli dashboard that shows them.

## Requirements

### Requirement: Each paced GitHub request counts one request by its resource
The rate limiter SHALL add 1 to `devops_cli_github_requests_total`, with the label `resource`, for each attempt that it paces. A gh command of `run_gh` and a request of the GitHub session are both counted, and each retry is counted again. The label is the rate-limit resource that the request spends.

#### Scenario: A gh command that GitHub refuses one time
- **WHEN** `run_gh` sends `gh api repos/<owner>/<repo>`, GitHub refuses the first attempt with a rate limit and the second attempt succeeds
- **THEN** `devops_cli_github_requests_total` has one point with the `resource` `core` and the value 2

#### Scenario: A GraphQL command
- **WHEN** `run_gh` sends `gh api graphql` and the attempt succeeds
- **THEN** `devops_cli_github_requests_total` has one point with the `resource` `graphql` and the value 1

#### Scenario: A request of the GitHub session
- **WHEN** the GitHub session sends `GET /user` and GitHub answers it
- **THEN** `devops_cli_github_requests_total` has one point with the `resource` `core` and the value 1

### Requirement: Each throttle is one observation of its wait
Each time devops-cli waits before it sends a refused GitHub request again, it SHALL add one observation of the wait in seconds to `devops_cli_github_throttle_wait_seconds`, with the label `resource`.

#### Scenario: A gh command with a Retry-After
- **WHEN** GitHub refuses the first attempt of `gh api -i repos/<owner>/<repo>` with a rate limit and `Retry-After: 7` in its HTTP response headers
- **THEN** `devops_cli_github_throttle_wait_seconds` has one observation of 7 with the `resource` `core`

#### Scenario: A request of the GitHub session with a Retry-After
- **WHEN** GitHub answers the first attempt of `GET /user` with 429 and `retry-after: 1`, and answers the second attempt
- **THEN** `devops_cli_github_throttle_wait_seconds` has one observation of 1 with the `resource` `core`

### Requirement: The GraphQL points that GitHub reports are counted
devops-cli SHALL add the cost that a GraphQL answer reports in `rateLimit.cost` to `devops_cli_github_graphql_points_total`.

#### Scenario: A GraphQL answer that costs 3 points
- **WHEN** `run_gh` sends `gh api graphql` and the answer holds `rateLimit` with `cost` 3
- **THEN** `devops_cli_github_graphql_points_total` has one point with the value 3

### Requirement: The devops-cli dashboard shows the GitHub requests
The dashboard `devops-cli.json` SHALL have the row "GitHub API" with hourly bars of the core requests that cost quota, of the requests of the other resources and of the GraphQL points, each with a Min interval of 1h, and the throttles and their wait in the range. The answers 304 SHALL be the stat "Free answers: 304 count in the range", and the Service budget limit and the 5,000 GraphQL points of a token SHALL be reference lines.

#### Scenario: The GitHub API row
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** the row "GitHub API" holds the panels "GitHub quota: core requests per hour", "GitHub quota: requests of the other resources per hour", "Throttles: count in the range", "Free answers: 304 count in the range", "Throttles: count and wait by resource in the range" and "GitHub quota: GraphQL points per hour"
- **AND** the core panel ranks `round(sum by (job) (increase(devops_cli_github_requests_total{job=~"$job",resource="core",status!="304"}[$__interval])))`, and the 304 stat queries `round(sum(increase(devops_cli_github_requests_total{job=~"$job",resource="core",status="304"}[$__range])))`

#### Scenario: The throttles in the range
- **WHEN** promtool evaluates the throttle panels over 24 h on a fixture histogram with 3 core throttles of 35 s and 1 graphql throttle of 5 s
- **THEN** the stat gives 4, and the table gives 3 and 35 s for core and 1 and 5 s for graphql

### Requirement: Each paced GitHub request names its method
Each count of `devops_cli_github_requests_total` SHALL carry the label `method`, the HTTP method of the request. A GraphQL request SHALL count as a POST, and a gh command other than `gh api` SHALL count as a POST when it writes and a GET when it reads.

#### Scenario: A gh command other than gh api
- **WHEN** `run_gh` sends `gh issue comment 7 --body Hello`, and then `gh issue list`
- **THEN** the first counts with `method` `POST` and the second with `method` `GET`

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

### Requirement: Each paced GitHub request names the HTTP status of its answer

The request counter SHALL name the HTTP status of the answer to each paced GitHub request in its `status` label. A request that gets no answer, and a gh command, SHALL name the status `none`.

#### Scenario: A 304 answer counts with its status
- **WHEN** the GitHub session sends a conditional GET and GitHub answers 304.
- **THEN** the counter has one sample for that attempt with `status` `304`.

#### Scenario: A gh command counts with status none
- **WHEN** the rate limiter paces a gh command.
- **THEN** the counter has one sample for that attempt with `status` `none`.

### Requirement: The rate limiter logs its pace lines at DEBUG

The rate limiter SHALL log each mandatory pause and each quota window reset at DEBUG level.

#### Scenario: A mandatory pause is logged at DEBUG
- **WHEN** the rate limiter delays a request for its quota.
- **THEN** the pause record has level DEBUG, and no record of that pause has level INFO.

### Requirement: No request of a Service round counts as other
Every request that a round of a Service lane sends SHALL name a row other than `other`. The read of the open work after a round SHALL name the row `idle_check`. The ast-grep rule `github-request-scope-row` SHALL fail on a call of `request_scope` in `src/` that names no `row`.

#### Scenario: Every lane runs a round
- **WHEN** every lane that `service_jobs` builds runs a round for a poll, each row of the table due and each row reading one issue
- **THEN** each request names a row of the table, `poll` or `idle_check`, and none names `other`

#### Scenario: A scope with no row
- **WHEN** ast-grep scans `with request_scope(repo=repo):` in a file under `src/`
- **THEN** the rule `github-request-scope-row` reports it

### Requirement: Declared rate-limit gauge instruments
`INSTRUMENTS` SHALL declare four gauges with the label `resource` only: `devops_cli_github_rate_limit_limit` (`1`), `devops_cli_github_rate_limit_remaining` (`1`), `devops_cli_github_rate_limit_used` (`1`), and `devops_cli_github_rate_limit_reset_seconds` (`s`).

#### Scenario: Four gauges declared and documented
- **WHEN** `tests/telemetry/test_telemetry_instruments.py` checks `INSTRUMENTS` and `docs/TELEMETRY.md`
- **THEN** All four gauges are `InstrumentKind.GAUGE` with unit `1` (`s` for reset), name only the `resource` label, and appear in `docs/TELEMETRY.md`.

### Requirement: Session, gh, and refresh rate-limit gauges
The rate limiter SHALL emit the rate-limit gauges for each non-absent header or resource field from GitHub session responses, `gh` command outputs, and `GET /rate_limit` refreshes, and SHALL change no gauge when a response carries no rate-limit header.

#### Scenario: Full, partial, headerless, and refresh answers
- **WHEN** A session or `gh` answer carries all five `x-ratelimit-*` headers, a second carries only `remaining` and `limit`, a third carries none, and `GET /rate_limit` returns `graphql` quotas
- **THEN** The gauges update only for the fields present in each answer and remain unchanged for absent fields or headerless answers.

### Requirement: The GitHub quota panels show the 2 largest jobs
The panels "GitHub quota: core requests per hour" and "GitHub quota: GraphQL points per hour" SHALL show the 2 jobs with the most requests or points in the time range and the other jobs as Other.

#### Scenario: The jobs of the core panel
- **WHEN** promtool evaluates the core panel on fixture counters of one job
- **THEN** query A gives the requests of that job, such as 2,880 in 24 h for roadmap-service

### Requirement: GitHub API row rate-limit panel
The `GitHub API` row of `k8s/devops/dashboards/devops-cli.json` SHALL include the timeseries panel `GitHub rate limit: share used by resource`, which divides `last_over_time` of `devops_cli_github_rate_limit_used` by `last_over_time` of `devops_cli_github_rate_limit_limit` of the same series, and takes the highest share of a job for each resource. It SHALL show the 2 resources with the largest share in the range, the highest share of the rest as Other, and a reference line at 100 %.

#### Scenario: Dashboard lint and query tests pass
- **WHEN** `tests/telemetry/test_telemetry_instruments.py` and `tests/prometheus/test_dashboard_queries.py` run
- **THEN** The panel sits in the `GitHub API` row, and its fixture cases give 0.0132 for graphql (66 of 5,000) and 0.0084 for core (42 of 5,000) in `promtool test rules`.

#### Scenario: Two jobs use one resource
- **WHEN** promtool evaluates the panel on fixture gauges where devops-cli has used 4,900 of 5,000 core requests and roadmap-service 1,000 of 15,000
- **THEN** query A gives 0.98 for core, not 4,900 of 15,000

### Requirement: GitHub wait and session duration histograms
The telemetry registry SHALL declare `devops_cli_github_pace_wait_seconds` (`resource`, `row`), `devops_cli_github_ledger_lock_wait_seconds` (`operation`, `row`), `devops_cli_service_budget_wait_seconds` (`repo`, `row`), and `devops_cli_github_session_request_seconds` (`resource`, `method`, `row`), and `GitHubRateLimiter`, `RequestWindows.admit`, and `SessionGitHubAPI._request` SHALL emit them with the labels of `request_labels()`.

#### Scenario: Pace sleep, lock wait, budget wait, and session request durations are observed
- **WHEN** `GitHubRateLimiter.acquire` sleeps 0s and 2s, `_hold_ledger_lock` waits on the lock, `RequestWindows.admit` admits a request, and `SessionGitHubAPI._request` completes a GET inside `request_scope(row="watch")`
- **THEN** each of the four histograms records its observation with the expected labels including `row="watch"`

### Requirement: Shared GraphQL rate-limit selection and row-labeled session cost
Service row GraphQL queries SHALL embed `GRAPHQL_RATE_LIMIT_SELECTION` from `src/devops_cli/github/rate_limiter.py` with no duplicate copy, and `GitHubClient.graphql` SHALL charge `data.rateLimit.cost` to `devops_cli_github_graphql_points_total` with the `row` label.

#### Scenario: Session GraphQL answer charges points with row label
- **WHEN** `GitHubClient.graphql` receives an answer with `data.rateLimit.cost == 3` inside `request_scope(row="watch")`
- **THEN** `devops_cli_github_graphql_points_total` records an increase of 3 with `row="watch"`

### Requirement: Each row pod command names its repository and row
The commands `sweep`, `implement`, `resolve`, `split`, `review due` and `review run` of `devops roadmap`, `devops ai rag ingest`, `devops repos onboard`, and the steps `review`, `fix-checks`, `fix-conflict`, `infra-plan` and `infra-apply` SHALL enter `request_scope(repo=<repository>, row=<row>)` around the requests of each repository. The row SHALL be the command name with underscores, `rag_ingest` for the ingest, `onboard` for `repos onboard` and `project_review` for both `review` commands.

#### Scenario: Two repositories in one sweep
- **WHEN** a test runs `devops roadmap sweep` over a `service.repos` of two repositories against a fake GitHub client, with one due row whose work sends a GitHub request
- **THEN** every point of `devops_cli_github_requests_total` has the `repo` label of the repository of its row and the `row` label of that row

#### Scenario: The sweep's own requests
- **WHEN** the pass of `devops roadmap sweep` over `example/one` sends a GitHub request outside any row
- **THEN** the point names `repo` `example/one` and `row` `sweep`

#### Scenario: A step command of a row
- **WHEN** `devops roadmap step fix-checks --repo example/one --pull 1` sends a GitHub request
- **THEN** the point names `repo` `example/one` and `row` `fix_checks`

#### Scenario: A resolve pod that names no repository
- **WHEN** the phases `prepare` and `publish` of `devops roadmap resolve` run with no `--repo` over `example/one` and `example/two`, and each sends a GitHub request for each repository
- **THEN** the points name `example/one` and `example/two`, each with `row` `resolve`

#### Scenario: A project review of each repository
- **WHEN** `devops roadmap review due --repo example/one` and `devops roadmap review due --repo example/two` each send a GitHub request
- **THEN** the points name `example/one` and `example/two`, each with `row` `project_review`

#### Scenario: The child process of a project review
- **WHEN** `devops roadmap review due --repo example/one --run` starts `devops roadmap review run` as a child process, and the child sends a GitHub request
- **THEN** the point names `repo` `example/one` and `row` `project_review`

#### Scenario: A drift check of each repository
- **WHEN** `devops repos onboard --all --plan` runs over two repositories of `service.repos`, or a readiness report of a project review starts `devops repos onboard example/one --plan` as a child process
- **THEN** each point names the repository it read and `row` `onboard`

#### Scenario: A RAG ingest of each repository
- **WHEN** `devops ai rag ingest` ingests two repositories of `service.repos` and sends a GitHub request for each
- **THEN** each point names the repository it read and `row` `rag_ingest`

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

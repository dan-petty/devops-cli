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
- **WHEN** GitHub refuses the first attempt of `gh api --include repos/<owner>/<repo>` with a rate limit and the header `Retry-After: 7`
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
- **WHEN** `k8s/devops/dashboards/devops-cli.json` is read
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
Each count of `devops_cli_github_requests_total` SHALL carry the labels `repo`, the repository of the roadmap Service worker whose round sent the request, and `row`, the job row that sent it. A round's own request SHALL name its loop: `poll`, or `webhook` when a trigger of the round or a scoped update is a webhook delivery. Each SHALL be `other` outside a worker. A request of the GitHub session SHALL count under the repository and the row of the thread that sent it.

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

#### Scenario: A scoped update
- **WHEN** a worker runs the scoped update of a webhook delivery
- **THEN** its requests outside the row of its job name the row `webhook`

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

### Requirement: A paginated devops gh api read of a REST GET counts each page
`devops gh api --paginate` SHALL read a REST GET of a path through the GitHub session, so that each page adds 1 to `devops_cli_github_requests_total` with the status of its answer. The session SHALL add `per_page=100` when the endpoint sets no `per_page`, as gh does. gh SHALL keep a GraphQL read, a write, an endpoint with a gh placeholder, a full URL, `--template`, `--cache` and any other gh flag. `--jq` SHALL run on each page.

#### Scenario: A listing of 4 pages
- **WHEN** `devops gh api 'repos/<owner>/<repo>/issues?state=open&per_page=1' --paginate` reads 4 linked pages from the GitHub fake
- **THEN** `devops_cli_github_requests_total` has one point with the `resource` `core`, the `status` `200` and the value 4
- **AND** the output is one JSON array that holds the items of the 4 pages

#### Scenario: A jq filter on each page
- **WHEN** `devops gh api ... --paginate --jq 'length, .[].number'` reads a page of 2 items and a page of 1 item
- **THEN** the output is the lines `2`, `1`, `2`, `1` and `3`

#### Scenario: An endpoint with no per_page
- **WHEN** `devops gh api 'repos/<owner>/<repo>/labels' --paginate --jq length` reads a listing of 150 labels from the GitHub fake
- **THEN** the first request URL holds `per_page=100`
- **AND** the session sends 2 requests, and the output is the lines `100` and `50`

#### Scenario: An endpoint that sets per_page
- **WHEN** `devops gh api 'repos/<owner>/<repo>/labels?per_page=50' --paginate` runs
- **THEN** the request URL holds `per_page=50` and no other `per_page`

#### Scenario: A read that gh keeps
- **WHEN** `devops gh api 'repos/:owner/:repo/issues' --paginate` runs
- **THEN** gh gets the argv with `--paginate`, and the GitHub session sends no request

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
The rate limiter SHALL emit the rate-limit gauges for each non-absent header or resource field from GitHub session responses, the output of `gh api --include`, and `GET /rate_limit` refreshes, and SHALL change no gauge when a response carries no rate-limit header.

#### Scenario: Full, partial, headerless, and refresh answers
- **WHEN** A session answer or the output of `gh api --include` carries all five `x-ratelimit-*` headers, a second carries only `remaining` and `limit`, a third carries none, and `GET /rate_limit` returns `graphql` quotas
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

### Requirement: Only the headers of gh api --include change the quota
The rate limiter SHALL change the quota ledger from the headers of `gh api --include` output only, and a line of any other stdout or of stderr that reads like a rate-limit header SHALL change no ledger value.

#### Scenario: A header-like line in a body
- **WHEN** a `gh` command with no `--include` prints the line `x-ratelimit-remaining: 1` in its body
- **THEN** the ledger keeps its remaining value

### Requirement: Each rate-limit retry and the last failure have a log level
`run_gh` SHALL log each rate-limit retry at INFO and SHALL log the last failed attempt once at WARNING.

#### Scenario: Retries and a final failure
- **WHEN** a fake `gh` refuses 3 attempts with a rate limit and `max_retries` is 2
- **THEN** the log holds 2 INFO retry lines and 1 WARNING line

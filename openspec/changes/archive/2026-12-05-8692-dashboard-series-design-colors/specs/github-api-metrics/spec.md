## ADDED Requirements

### Requirement: The GitHub quota panels show the 2 largest jobs
The panels "GitHub quota: core requests per hour" and "GitHub quota: GraphQL points per hour" SHALL show the 2 jobs with the most requests or points in the time range and the other jobs as Other.

#### Scenario: The jobs of the core panel
- **WHEN** promtool evaluates the core panel on fixture counters of one job
- **THEN** query A gives the requests of that job, such as 2,880 in 24 h for roadmap-service

## MODIFIED Requirements

### Requirement: The devops-cli dashboard shows the GitHub requests
The dashboard `devops-cli.json` SHALL have the row "GitHub API" with hourly bars of the core requests that cost quota, of the requests of the other resources and of the GraphQL points, each with a Min interval of 1h, and the throttles and their wait in the range. The answers 304 SHALL be the stat "Free answers: 304 count in the range", and the Service budget limit and the 5,000 GraphQL points of a token SHALL be reference lines.

#### Scenario: The GitHub API row
- **WHEN** `k8s/devops/dashboards/devops-cli.json` is read
- **THEN** the row "GitHub API" holds the panels "GitHub quota: core requests per hour", "GitHub quota: requests of the other resources per hour", "Throttles: count in the range", "Free answers: 304 count in the range", "Throttles: count and wait by resource in the range" and "GitHub quota: GraphQL points per hour"
- **AND** the core panel ranks `round(sum by (job) (increase(devops_cli_github_requests_total{job=~"$job",resource="core",status!="304"}[$__interval])))`, and the 304 stat queries `round(sum(increase(devops_cli_github_requests_total{job=~"$job",resource="core",status="304"}[$__range])))`

#### Scenario: The throttles in the range
- **WHEN** promtool evaluates the throttle panels over 24 h on a fixture histogram with 3 core throttles of 35 s and 1 graphql throttle of 5 s
- **THEN** the stat gives 4, and the table gives 3 and 35 s for core and 1 and 5 s for graphql

### Requirement: GitHub API row rate-limit panel
The `GitHub API` row of `k8s/devops/dashboards/devops-cli.json` SHALL include the timeseries panel `GitHub rate limit: share used by resource`, which divides `last_over_time` of `devops_cli_github_rate_limit_used` by `last_over_time` of `devops_cli_github_rate_limit_limit` of the same series, and takes the highest share of a job for each resource. It SHALL show the 2 resources with the largest share in the range, the highest share of the rest as Other, and a reference line at 100 %.

#### Scenario: Dashboard lint and query tests pass
- **WHEN** `tests/telemetry/test_telemetry_instruments.py` and `tests/prometheus/test_dashboard_queries.py` run
- **THEN** The panel sits in the `GitHub API` row, and its fixture cases give 0.0132 for graphql (66 of 5,000) and 0.0084 for core (42 of 5,000) in `promtool test rules`.

#### Scenario: Two jobs use one resource
- **WHEN** promtool evaluates the panel on fixture gauges where devops-cli has used 4,900 of 5,000 core requests and roadmap-service 1,000 of 15,000
- **THEN** query A gives 0.98 for core, not 4,900 of 15,000

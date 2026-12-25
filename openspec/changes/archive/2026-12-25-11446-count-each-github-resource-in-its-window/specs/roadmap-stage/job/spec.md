# Spec Delta

## MODIFIED Requirements

### Requirement: The rules read the series of the stage Jobs
Each Service rule on model requests, GitHub writes, throttles or web searches SHALL select `job=~"roadmap-service|roadmap-stage"`. `RoadmapServiceToolUnused` and the writes of `RoadmapServiceSelfDeliveriesHigh` SHALL select `job=~"roadmap-service|roadmap-.+"`. `RoadmapServiceGitHubRequestsHigh` SHALL read the Service alone. `RoadmapStageGitHubRequestsHigh` SHALL compare the `core` requests of each stage `instance` with 90% of `devops_cli_service_budget_limit_requests{job="roadmap-service"}`.

#### Scenario: A rule reads the series of a stage Job
- **WHEN** `promtool test rules` evaluates 300 GitHub requests of the Service and 300 of a stage Job in an hour, with `devops_cli_service_budget_limit_requests{job="roadmap-service"}` of 500
- **THEN** neither request alert fires

#### Scenario: A stage Job near the shared budget
- **WHEN** `promtool test rules` evaluates 960 GitHub requests of a stage Job in an hour with `devops_cli_service_budget_limit_requests{job="roadmap-service"}` of 500
- **THEN** `RoadmapStageGitHubRequestsHigh` fires

#### Scenario: Stage requests below 90% of the Service limit stay quiet
- **WHEN** `promtool test rules` evaluates 300 GitHub requests of a stage Job in an hour with `devops_cli_service_budget_limit_requests{job="roadmap-service"}` of 500
- **THEN** `RoadmapStageGitHubRequestsHigh` does not fire

#### Scenario: The GraphQL requests of a stage Job do not count
- **WHEN** `promtool test rules` evaluates 300 `core` and 240 GraphQL requests of a stage Job in an hour with `devops_cli_service_budget_limit_requests{job="roadmap-service"}` of 500
- **THEN** `RoadmapStageGitHubRequestsHigh` does not fire

#### Scenario: Two concurrent stage Jobs below the shared budget
- **WHEN** `promtool test rules` evaluates two stage Job instances that each send 420 GitHub requests in an hour with `devops_cli_service_budget_limit_requests{job="roadmap-service"}` of 500
- **THEN** `RoadmapStageGitHubRequestsHigh` does not fire

#### Scenario: The fixture supplies only the Service limit series
- **WHEN** `promtool test rules` runs the `RoadmapStageGitHubRequestsHigh` cases of `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`
- **THEN** the command exits 0 and each case supplies `devops_cli_service_budget_limit_requests{job="roadmap-service"}` as its limit series and no `job="roadmap-stage"` limit series

#### Scenario: The live rule linter finds the limit series
- **WHEN** the deployed rule is checked with `uv run devops prometheus query 'pint_problem{name="RoadmapStageGitHubRequestsHigh"}'`
- **THEN** no finding has the severity `bug` and no finding names `devops_cli_service_budget_limit_requests`

#### Scenario: The unused-tool rule reads the Coder Jobs
- **WHEN** a tool of the row `implement` has no call in 7 days and the Job `roadmap-implement` made runs in that time
- **THEN** `RoadmapServiceToolUnused` fires for that tool

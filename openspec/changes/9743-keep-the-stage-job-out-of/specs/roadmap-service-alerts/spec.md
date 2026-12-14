## MODIFIED Requirements

### Requirement: A high request volume warns
`RoadmapServiceGitHubRequestsHigh` SHALL fire when `service:devops_cli_service_budget_requests_per_limit:ratio` of the group `roadmap-service-recording` is above 0.9, and its summary SHALL give the share of the hourly GitHub budget that the Service used, as a percentage. `RoadmapServiceModelRequestsHigh` SHALL fire above 352 model requests in 1 hour that the cache did not answer, SHALL count the first value of a new series, and SHALL NOT count a series from before the hour.

#### Scenario: 600 GitHub requests in an hour
- **WHEN** `promtool test rules` evaluates the recorded budget ratio at 1.2
- **THEN** `RoadmapServiceGitHubRequestsHigh` fires, and the summary gives 120% of the budget

#### Scenario: 400 GitHub requests in an hour with a limit of 500
- **WHEN** `promtool test rules` evaluates the recorded budget ratio at 0.8
- **THEN** `RoadmapServiceGitHubRequestsHigh` stays quiet

#### Scenario: 900 GitHub requests in an hour with a limit of 2000
- **WHEN** `promtool test rules` evaluates the recorded budget ratio at 0.45
- **THEN** `RoadmapServiceGitHubRequestsHigh` stays quiet

#### Scenario: 1900 GitHub requests in an hour with a limit of 2000
- **WHEN** `promtool test rules` evaluates the recorded budget ratio at 0.95
- **THEN** `RoadmapServiceGitHubRequestsHigh` fires, and the summary gives 95% of the budget

#### Scenario: A GitHub request stream that starts in the hour
- **WHEN** `promtool test rules` evaluates the recorded budget ratio of a new stream, whose first sample is 0.6 and that rises to 1.04
- **THEN** `RoadmapServiceGitHubRequestsHigh` fires

#### Scenario: A sparse GitHub request stream from before the hour
- **WHEN** `promtool test rules` evaluates the recorded budget ratio at 0.4, with no sample before the hour
- **THEN** `RoadmapServiceGitHubRequestsHigh` stays quiet

#### Scenario: A model request stream that starts in the hour
- **WHEN** `promtool test rules` evaluates a new stream of model requests that the cache did not answer, whose first sample is 250 and that grows to 415, beside the same stream of cached answers
- **THEN** `RoadmapServiceModelRequestsHigh` fires, and the summary gives 415

#### Scenario: Cached model answers
- **WHEN** the Service sent 300 model requests and the cache answered 600 more in an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet

#### Scenario: 600 GitHub requests in an hour, 480 of them answered 304
- **WHEN** `promtool test rules` evaluates the recorded budget ratio at 0.24, the share of the 120 requests that GitHub counted
- **THEN** `RoadmapServiceGitHubRequestsHigh` stays quiet

#### Scenario: A Job reading stays out of the ratio
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the ratio rule with `job=~"roadmap-service|roadmap-.+"` and `job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"`, a `roadmap-service` spent count of 250 and spent counts of 450, 400, 350 and 300 for the jobs `roadmap-stage`, `roadmap-implement`, `roadmap-fix-checks` and `roadmap-fix-conflict`, each of a limit of 500
- **THEN** the case records the ratio at 0.5, the reading of the Service alone

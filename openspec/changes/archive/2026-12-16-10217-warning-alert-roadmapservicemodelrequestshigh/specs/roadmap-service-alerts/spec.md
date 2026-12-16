## MODIFIED Requirements

### Requirement: A high request volume warns
`RoadmapServiceGitHubRequestsHigh` SHALL fire when `service:devops_cli_service_budget_requests_per_limit:ratio` of the group `roadmap-service-recording` is above 0.9, and its summary SHALL give the share of the hourly GitHub budget that the Service used, as a percentage. `RoadmapServiceModelRequestsHigh` SHALL fire above 3 times the median hourly count of the last 7 days, and above 352, after 30 minutes, counting the first value of a new series and not a series from before the hour.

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

#### Scenario: A steady volume at the baseline
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a stream of 200 model requests an hour that the cache did not answer, for 190 hours
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet, and the limit of the rule is 600

#### Scenario: A burst above 3 times the median of the last 7 days
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 168 model requests an hour for 7 days that rise to 700 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 169th hour and fires at the 170th hour, the summary gives 700, and the limit of the rule is 504

#### Scenario: A baseline of 0 stays quiet under the floor
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 0 model requests an hour for 7 days that then send 200 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 173rd hour

#### Scenario: A baseline of 0 fires above the floor
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 0 model requests an hour for 7 days that then send 400 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` fires at the 173rd hour, and the summary gives 400

#### Scenario: A model request stream that starts in the hour
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a stream of 168 model requests an hour for 7 days, beside a series of another operation that starts at the 168th hour with 400 requests an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 169th hour and fires at the 170th hour, and the summary gives 568

#### Scenario: The model requests of the stage Jobs count with those of the Service
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the Service at 120 and the stage Jobs at 48 model requests an hour for 7 days, that then send 400 and 300 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 169th hour and fires at the 170th hour, and the summary gives 700

#### Scenario: A burst more than 7 days back stays out of the median
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 720 model requests an hour for the first 4 hours, 160 an hour for the next 170 hours, and 720 an hour again
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 174th hour and fires at the 177th hour, the summary gives 720, and the limit of the rule is 480

#### Scenario: Cached model answers
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 200 model requests an hour that the cache did not answer, for 190 hours, beside a stream of 600 cached answers an hour and a stream of 250 requests an hour of the job `devops-cli`
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet

#### Scenario: 600 GitHub requests in an hour, 480 of them answered 304
- **WHEN** `promtool test rules` evaluates the recorded budget ratio at 0.24, the share of the 120 requests that GitHub counted
- **THEN** `RoadmapServiceGitHubRequestsHigh` stays quiet

#### Scenario: A Job reading stays out of the ratio
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the ratio rule with `job=~"roadmap-service|roadmap-.+"` and `job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"`, a `roadmap-service` spent count of 250 and spent counts of 450, 400, 350 and 300 for the jobs `roadmap-stage`, `roadmap-implement`, `roadmap-fix-checks` and `roadmap-fix-conflict`, each of a limit of 500
- **THEN** the case records the ratio at 0.5, the reading of the Service alone

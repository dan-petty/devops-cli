## REMOVED Requirements

### Requirement: A high request volume warns
**Reason**: The GitHub alert read a gauge that no scraped process sets, and it now reads the waits.
**Migration**: The requirements "Long waits for the request window warn" and "A high volume of model requests warns" replace it.

## ADDED Requirements

### Requirement: Long waits for the request window warn
`RoadmapServiceGitHubRequestsHigh` SHALL fire when the requests of the jobs `roadmap-.+` waited more than 900 seconds for the shared request window in one hour, and its summary SHALL give that time. The recorded budget ratio SHALL hold the reading of the Service alone.

#### Scenario: The requests of one pod wait 20 minutes in an hour
- **WHEN** `promtool test rules` evaluates a histogram `devops_cli_service_budget_wait_seconds` whose sum grows by 1,200 seconds in one hour
- **THEN** `RoadmapServiceGitHubRequestsHigh` fires, and the summary gives `20m 0s`

#### Scenario: Three pods that start in the hour wait 1,000 seconds together
- **WHEN** `promtool test rules` evaluates three pods that start in the hour, two of which send their histogram one time only
- **THEN** `RoadmapServiceGitHubRequestsHigh` fires, and the summary gives `16m 40s`

#### Scenario: A full window that no request waits for
- **WHEN** `promtool test rules` evaluates a recorded budget ratio of 1 and requests that wait 6 seconds in one hour
- **THEN** `RoadmapServiceGitHubRequestsHigh` stays quiet

#### Scenario: The waits of an earlier hour
- **WHEN** `promtool test rules` evaluates a pod that waited 5,000 seconds and ended 80 minutes ago, and a pod that waited 5,000 seconds 90 minutes ago and still runs
- **THEN** `RoadmapServiceGitHubRequestsHigh` stays quiet

#### Scenario: The waits of a workstation
- **WHEN** `promtool test rules` evaluates a histogram of the job `devops-cli` whose sum grows by 3,600 seconds in one hour
- **THEN** `RoadmapServiceGitHubRequestsHigh` stays quiet

#### Scenario: A Job reading stays out of the ratio
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the ratio rule with `job=~"roadmap-service|roadmap-.+"` and `job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"`, a `roadmap-service` spent count of 250 and spent counts of 450, 400, 350 and 300 for the jobs `roadmap-stage`, `roadmap-implement`, `roadmap-fix-checks` and `roadmap-fix-conflict`, each of a limit of 500
- **THEN** the case records the ratio at 0.5, the reading of the Service alone

### Requirement: A high volume of model requests warns
`RoadmapServiceModelRequestsHigh` SHALL fire above 3 times the median hourly count of the last 7 days, and above 352, after 30 minutes, counting the first value of a new series and not a series from before the hour.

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

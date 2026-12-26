## MODIFIED Requirements

### Requirement: Each selector names the Service

Each selector of a `devops_cli_` series in the group SHALL name the job of the pods that send it: `roadmap-service`, `roadmap-sweep`, each job `roadmap-.+` or, for `RoadmapServiceGitHubThrottled`, also `roadmap-stage`. Each kube-state-metrics selector SHALL have `namespace="devops"` and the deployment `roadmap-service` or its pods. Each cAdvisor selector SHALL have `namespace="devops"`. Only `DevopsPodProcessesNearLimit` selects each pod of the namespace.

#### Scenario: The selectors of the group

- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-service"`, `job="roadmap-sweep"`, for `RoadmapServiceGitHubThrottled` `job=~"roadmap-service|roadmap-stage"`, or, for `RoadmapServiceGitHubRequestsHigh` and `RoadmapServiceModelRequestsHigh`, `job=~"roadmap-.+"`, each `kube_` selector uses `namespace="devops"` and `deployment="roadmap-service"` or `pod=~"roadmap-service-.+"`, and each `container_` selector uses `namespace="devops"`

#### Scenario: A workstation's series

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with the same series under `job="devops-cli"` or `job="kubernetes-pods"`
- **THEN** no alert of the group counts it, and a `devops_cli_` selector names only a series that the Service or a row pod sends, the kube-state-metrics keeps, or cAdvisor gives for a pod of namespace `devops`

### Requirement: The Service's activity has its own alert group
The rule group `roadmap-service-activity` SHALL hold these warning alerts in `k8s/devops/monitoring/prometheus-rules-values.yaml`: `RoadmapServiceGitHubWritesHigh`, `RoadmapServiceSelfDeliveriesHigh`, `RoadmapServiceWebSearchRefused` and `RoadmapServiceAlternativesNotSearching`. Each selector SHALL select only `roadmap-service` or a `roadmap-` Job, and each `devops_cli_web_searches_total` selector SHALL use `job=~"roadmap-service|roadmap-.+"`. Each description SHALL point to `docs/CLUSTER.md`.

#### Scenario: The selectors of the group
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-service"`, `job=~"roadmap-.+"` or `job=~"roadmap-service|roadmap-.+"`, and each selector of `devops_cli_web_searches_total` uses `job=~"roadmap-service|roadmap-.+"`

### Requirement: A burst of writes or of own deliveries warns

`RoadmapServiceGitHubWritesHigh` SHALL fire above 600 `POST`, `PUT`, `PATCH` and `DELETE` REST requests of all roadmap jobs in 1 hour. `RoadmapServiceSelfDeliveriesHigh` SHALL fire after 30 minutes above 4 `self` deliveries for each write of `roadmap-service` and the `roadmap-` Jobs, at 50 writes or more. It SHALL NOT be read as a loop guard: another bot's deliveries are not `self`. Both SHALL count the first value of a series that starts in the hour.

#### Scenario: 660 writes in an hour
- **WHEN** `promtool test rules` evaluates REST POST and PATCH requests of the Service that add up to 660 in an hour, beside GET, GraphQL and workstation requests
- **THEN** `RoadmapServiceGitHubWritesHigh` fires, and the summary gives 660

#### Scenario: 700 writes of the sweep pods in an hour
- **WHEN** `promtool test rules` evaluates two pods of the job `roadmap-sweep` that start in the hour and send 300 and 400 REST writes, beside a pod that ended in the hour before
- **THEN** `RoadmapServiceGitHubWritesHigh` fires, and the summary gives 700

#### Scenario: 1200 writes of a workstation in an hour
- **WHEN** `promtool test rules` evaluates 1200 REST writes of the job `devops-cli` in an hour
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: 360 writes in an hour
- **WHEN** `promtool test rules` evaluates REST POST and PATCH requests of the Service that add up to 360 in an hour, beside GET, GraphQL and workstation requests
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: 307 writes in an hour
- **WHEN** `promtool test rules` evaluates 307 REST writes of the Service in an hour
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: 240 writes in an hour
- **WHEN** `promtool test rules` evaluates 240 REST writes of the Service in an hour
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: Requests with no method label
- **WHEN** `promtool test rules` evaluates 660 REST requests of the Service in an hour, in a series with no `method` label
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: The write methods of the rule
- **WHEN** `promtool test rules` evaluates `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`
- **THEN** `RoadmapServiceGitHubWritesHigh` matches each method of `CONST_GH_MUTATION_HTTP_METHODS` and no other

#### Scenario: 180 deliveries of the Service's own writes
- **WHEN** `promtool test rules` evaluates 180 self deliveries in an hour with no write series
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet

#### Scenario: A ratio of 1.2 at 250 writes an hour
- **WHEN** `promtool test rules` evaluates 300 self deliveries and 250 writes in an hour (ratio 1.2)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet

#### Scenario: A ratio of 5 fires after 30 minutes
- **WHEN** `promtool test rules` evaluates 300 self deliveries and 60 writes in an hour (ratio 5), quiet at 60 minutes
- **THEN** `RoadmapServiceSelfDeliveriesHigh` fires at 90 minutes, and the summary gives 5.0

#### Scenario: The writes of a roadmap Job count
- **WHEN** `promtool test rules` evaluates 300 self deliveries, 60 writes of `roadmap-service` and 60 writes of `roadmap-implement` in an hour (ratio 2.5)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet

#### Scenario: The write floor counts each roadmap Job
- **WHEN** `promtool test rules` evaluates 300 self deliveries, 30 writes of `roadmap-service` and 30 writes of `roadmap-fix-checks` in an hour (ratio 5)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` fires at 90 minutes, and the summary gives 5.0

#### Scenario: A ratio above 4 with fewer than 50 writes
- **WHEN** `promtool test rules` evaluates 300 self deliveries and 30 writes in an hour (ratio 10)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet

### Requirement: A high volume of model requests warns
`RoadmapServiceModelRequestsHigh` SHALL count the model requests of all roadmap jobs that the cache did not answer. It SHALL fire above 3 times the median hourly count of the last 7 days, and above 1500, after 30 minutes, counting the first value of a new series and not a series from before the hour.

#### Scenario: A steady volume at the baseline
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a stream of 600 model requests an hour that the cache did not answer, for 190 hours
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet, and the limit of the rule is 1800

#### Scenario: A burst above 3 times the median of the last 7 days
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 600 model requests an hour for 7 days that rise to 2400 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 169th hour and fires at the 170th hour, the summary gives 2400, and the limit of the rule is 1800

#### Scenario: A rise to 2.5 times the median
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 800 model requests an hour for 7 days that rise to 2000 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 173rd hour

#### Scenario: A baseline of 0 stays quiet under the floor
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 0 model requests an hour for 7 days that then send 1200 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 173rd hour

#### Scenario: A baseline of 0 fires above the floor
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 0 model requests an hour for 7 days that then send 2000 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` fires at the 173rd hour, and the summary gives 2000

#### Scenario: A model request stream that starts in the hour
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a stream of 600 model requests an hour for 7 days, beside a series of another operation that starts at the 168th hour with 1600 requests an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 169th hour and fires at the 170th hour, and the summary gives 2200

#### Scenario: The model requests of the stage Jobs count with those of the Service
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the Service at 480 and the stage Jobs at 120 model requests an hour for 7 days, that then send 1400 and 1000 an hour
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 169th hour and fires at the 170th hour, and the summary gives 2400

#### Scenario: A burst of the refine and implement pods
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the sweep at 100 model requests an hour for 7 days, beside pods of `roadmap-refine` and `roadmap-implement` that start, send 1700 and then 1900 requests in two hours, and end
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 169th hour and fires at the 170th hour, and the summary gives 2000

#### Scenario: A burst of a workstation
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of the sweep at 100 model requests an hour, beside the job `devops-cli` that goes from 0 to 3000 an hour after 7 days
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 173rd hour

#### Scenario: A burst more than 7 days back stays out of the median
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 2400 model requests an hour for the first 4 hours, 520 an hour for the next 170 hours, and 2400 an hour again
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet at the 174th hour and fires at the 177th hour, the summary gives 2400, and the limit of the rule is 1560

#### Scenario: Cached model answers
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 600 model requests an hour that the cache did not answer, for 190 hours, beside a stream of 1800 cached answers an hour and a stream of 3000 requests an hour of the job `devops-cli`
- **THEN** `RoadmapServiceModelRequestsHigh` stays quiet

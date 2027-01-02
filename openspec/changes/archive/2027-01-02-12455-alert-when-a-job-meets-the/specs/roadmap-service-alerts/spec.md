## MODIFIED Requirements

### Requirement: A spent provider key is critical
`RoadmapProviderKeySpendLimit` SHALL be an alert of the group `roadmap-service` with critical severity and no wait. It SHALL fire for a `repo` while, for the class `spend_limit`, `sum by (repo) (sum_over_time(devops_cli:job_spend_limit:count1m[1h])) > 0` or `repo_row_class:devops_cli_service_job_suspended:max` is above 0.

#### Scenario: A stage Job on a spent key
- **WHEN** `promtool test rules tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml` evaluates one sample of 1 for `devops_cli:job_spend_limit:count1m{roadmap_job="stage",repo="example/app"}` and no sample of `devops_cli_service_stage_jobs_total` or `devops_cli_service_implement_failures_total`
- **THEN** `RoadmapProviderKeySpendLimit` fires with the repository at once, and stops 1 hour after the sample

#### Scenario: An implement Job or a suspended row on a spent key
- **WHEN** `promtool test rules` evaluates a sample of 1 for `devops_cli:job_spend_limit:count1m{roadmap_job="implement",repo="example/app"}`, or the suspended gauge of the row `refine` with `class="spend_limit"` at 1
- **THEN** `RoadmapProviderKeySpendLimit` fires with the repository

#### Scenario: Another class
- **WHEN** `promtool test rules` evaluates the suspended gauge with `class="provider"` or `class="ci_infra"` at 1
- **THEN** `RoadmapProviderKeySpendLimit` stays quiet

#### Scenario: A series of another job
- **WHEN** `promtool test rules` evaluates `devops_cli_service_stage_jobs_total` or `devops_cli_service_implement_failures_total` with `class="spend_limit"` and `job="devops-cli"`, and the suspended gauge with `class="spend_limit"` and `job="devops-cli"`
- **THEN** `RoadmapProviderKeySpendLimit` stays quiet

#### Scenario: The row succeeds in a later pod
- **WHEN** one sweep pod sends the suspended gauge of `class="spend_limit"` at 1, and a later sweep pod sends it at 0
- **THEN** `RoadmapProviderKeySpendLimit` stops

### Requirement: The spend-limit alert names the person step
The description of `RoadmapProviderKeySpendLimit` SHALL name a model call of the Service or of a roadmap Job, the repository, the spend limit and the person step: raise the spend limit of the provider key, or change the key in the gateway. The summary SHALL name the spend limit and the repository. The description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name the alert and say what to check. `RoadmapServiceJobsFailing` SHALL NOT change.

#### Scenario: The text of the alert
- **WHEN** `promtool test rules` evaluates the alert for `example/app`
- **THEN** its summary names the spend limit and `example/app`, its description names a roadmap Job and the person step, and it ends with `(docs/CLUSTER.md, Roadmap service)`

### Requirement: Each alert on a row pod series has a case with the job of that pod
For each alert below, the promtool cases SHALL hold a firing case whose input holds only the series that the alert reads: raw series of the pod job, or for `RoadmapProviderKeySpendLimit` the recorded series. Each alert SHALL also have a quiet case with `job="devops-cli"`, or with `job="roadmap-service"` for a gauge that the Service does not send.

#### Scenario: The six alerts fire for the series of their pods
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases
- **THEN** the command exits 0, and each of the six alerts fires in a case whose input holds only its own series: `RoadmapServiceJobsFailing`, `RoadmapFixChecksJobWithoutResult`, `RoadmapServiceImplementConsecutiveFailures` and `RoadmapServiceRowSuspended` with `job="roadmap-sweep"`, `RoadmapServiceWebhookDeliveriesFailed` with `job="roadmap-metrics"`, and `RoadmapProviderKeySpendLimit` with `devops_cli:job_spend_limit:count1m` or `repo_row_class:devops_cli_service_job_suspended:max`

#### Scenario: The metrics row fails while another row succeeds
- **WHEN** `promtool test rules` evaluates errors of the row `metrics` with `job="roadmap-metrics"` beside successes of the row `watch` with `job="roadmap-sweep"`, both of `example/app`
- **THEN** `RoadmapServiceJobsFailing` fires with the row `metrics` after 30 minutes, and it does not fire for the row `watch`

#### Scenario: The alerts on the gauges and on the page fetches fire for the series of their pods
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, `roadmap_service_activity_hourly_tests.yaml` and `browser_tests.yaml`
- **THEN** the command exits 0, `RoadmapServiceItemStuck` fires with `job="roadmap-metrics"`, `RoadmapIssueTwoBranches` and `RoadmapServiceAlternativesNotSearching` fire with `job="roadmap-sweep"`, and `PageTextFetchesFailing` fires in a case with only `job="roadmap-alternatives"` and in a case with only `job="roadmap-refine"`

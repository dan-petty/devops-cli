## MODIFIED Requirements

### Requirement: The roadmap Service has its own alert group

The rule group `roadmap-service` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `RoadmapServiceGitHubThrottled`, `RoadmapServiceJobsFailing`, `RoadmapSweepStalled`, `RoadmapServiceRestarted`, `RoadmapServiceUnavailable`, `RoadmapServiceGitHubRequestsHigh` and `RoadmapServiceModelRequestsHigh`, and promtool SHALL accept them.

#### Scenario: promtool reads the rules

- **WHEN** `promtool check rules` runs over the alert rules of the values file
- **THEN** it accepts each expression and each annotation template, and the throttle alert holds the severity `warning`

### Requirement: Each selector names the Service

Each selector of a `devops_cli_` series in the group SHALL name the job of the pods that send it: `roadmap-service`, `roadmap-sweep` or, for `RoadmapServiceGitHubThrottled`, also `roadmap-stage`. Each kube-state-metrics selector SHALL have `namespace="devops"` and the deployment `roadmap-service` or its pods. Each cAdvisor selector SHALL have `namespace="devops"`. Only `DevopsPodProcessesNearLimit` selects each pod of the namespace.

#### Scenario: The selectors of the group

- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-service"`, `job="roadmap-sweep"` or, for `RoadmapServiceGitHubThrottled`, `job=~"roadmap-service|roadmap-stage"`, each `kube_` selector uses `namespace="devops"` and `deployment="roadmap-service"` or `pod=~"roadmap-service-.+"`, and each `container_` selector uses `namespace="devops"`

#### Scenario: A workstation's series

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with the same series under `job="devops-cli"` or `job="kubernetes-pods"`
- **THEN** no alert of the group counts it, and a `devops_cli_` selector names only a series that the Service or a row pod sends, the kube-state-metrics keeps, or cAdvisor gives for a pod of namespace `devops`

### Requirement: The gauge of failed deliveries follows the last read
Each good read of the metrics row SHALL send one sample for each code that it finds, or one sample of 0 with the code `none` when it finds no failed delivery. It SHALL use no memory of the codes of an earlier read. A read that fails SHALL fail the row and SHALL send no sample.

#### Scenario: The refusals end
- **WHEN** a read sends the code `403` at 2, and a read of a new process with empty memory finds no failed delivery
- **THEN** the second read sends 0 with the code `none`

#### Scenario: A refused read
- **WHEN** GitHub refuses the read of the hooks
- **THEN** the read raises `GitHubOperationError`, and it sends no sample

### Requirement: Failed App deliveries warn
The rule group `roadmap-service-webhooks` SHALL hold the warning alert `RoadmapServiceWebhookDeliveriesFailed`. It SHALL fire when `devops_cli_service_webhook_delivery_failures{job="roadmap-metrics"}` of the newest pod of a `repo`, added by `repo`, is more than 5. Its summary and its description SHALL name the repository. Its description SHALL name the unresolved deliveries and the redeliver row, and SHALL end with `(docs/CLUSTER.md, Roadmap service)`.

#### Scenario: More than 5 failed deliveries of one repository
- **WHEN** `promtool test rules` evaluates 5 unresolved failed App deliveries of one repository, then 6
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stays quiet at 5, and fires at 6 with the label `repo` of that repository

#### Scenario: A secret mismatch fires the existing alert
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with `devops_cli_service_webhook_delivery_failures` above 5 and code `401` for one repository
- **THEN** the command exits 0 and the case shows a firing series for `RoadmapServiceWebhookDeliveriesFailed` with the label `repo` of that repository

#### Scenario: Another repository and another job
- **WHEN** `promtool test rules` evaluates 3 failed App deliveries of another repository, and 20 of the job `devops-cli`
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` does not fire for them

#### Scenario: The refusals end
- **WHEN** one metrics pod sends 8 with the code `403`, and a later metrics pod sends 0 with the code `none`
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stops

#### Scenario: The description names the unresolved deliveries and the redeliver row
- **WHEN** `promtool test rules` evaluates 6 unresolved failed App deliveries of one repository
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` fires, and its annotation `description` holds `unresolved` and `redeliver`, and ends with `(docs/CLUSTER.md, Roadmap service)`

#### Scenario: Two codes of two pods
- **WHEN** one metrics pod sends 4 with the code `403`, and a later metrics pod sends 4 with the code `500`
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stays quiet

### Requirement: A spent provider key is critical
`RoadmapProviderKeySpendLimit` SHALL be an alert of the group `roadmap-service` with critical severity and no wait. It SHALL fire for a `repo` while, for the class `spend_limit`, `devops_cli_service_stage_jobs_total` with `result="failed"` or `devops_cli_service_implement_failures_total` of the job `roadmap-sweep` increased in the last hour, or `repo_row_class:devops_cli_service_job_suspended:max` is above 0.

#### Scenario: A stage Job on a spent key
- **WHEN** `promtool test rules` evaluates a stage Job counter of `example/app` with `result="failed"` and `class="spend_limit"` that increases by 1
- **THEN** `RoadmapProviderKeySpendLimit` fires with the repository at once, and stops 1 hour after the increase

#### Scenario: An implement Job or a suspended row on a spent key
- **WHEN** `promtool test rules` evaluates the implement failure counter with `class="spend_limit"` that increases by 1, or the suspended gauge of the row `refine` with `class="spend_limit"` at 1
- **THEN** `RoadmapProviderKeySpendLimit` fires with the repository

#### Scenario: Another class
- **WHEN** `promtool test rules` evaluates the same series with `class="provider"` or `class="ci_infra"`
- **THEN** `RoadmapProviderKeySpendLimit` stays quiet

#### Scenario: A series of another job
- **WHEN** `promtool test rules` evaluates the series with `class="spend_limit"` and `job="devops-cli"`
- **THEN** no alert counts it

#### Scenario: The row succeeds in a later pod
- **WHEN** one sweep pod sends the suspended gauge of `class="spend_limit"` at 1, and a later sweep pod sends it at 0
- **THEN** `RoadmapProviderKeySpendLimit` stops

### Requirement: Three consecutive implement failures of one class warn
`RoadmapServiceImplementConsecutiveFailures` SHALL fire with the severity `warning` and no wait when `devops_cli_service_implement_consecutive_failures{job="roadmap-sweep"}` of the newest pod is 3 or more for one repository and one failure class. Its expression MUST NOT select or group by `pod` or `instance`.

#### Scenario: A count of 3 fires
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with the gauge at 3 for `repo="example/app"` and `class="plan_defect"`
- **THEN** the alert fires for that repository and class

#### Scenario: A count below 3 and a workstation stay quiet
- **WHEN** the promtool case holds a gauge of 2, a gauge of 0 and a series of `job="devops-cli"` at 5
- **THEN** the alert does not fire for them

#### Scenario: The series moves to a new pod
- **WHEN** a sweep pod sends 3, a later sweep pod sends 4, and a third sweep pod sends 0, all for the same repository and class
- **THEN** the alert still fires after the second pod, and it stops after the third pod

## ADDED Requirements

### Requirement: A low GitHub budget warns

`RoadmapServiceGitHubThrottled` SHALL fire with warning severity after 10 minutes while the remaining GitHub budget of the resources `core` and `graphql` is under 0.1, and it SHALL NOT fire on a throttle wait. It SHALL read each budget gauge with `last_over_time` over 30 minutes, so that samples that are more than 5 minutes apart still hold the condition for the 10 minutes.

#### Scenario: One throttle

- **WHEN** the promtool case holds one throttle wait sample of 2 s for `core` while the remaining budget ratio is 0.5
- **THEN** `RoadmapServiceGitHubThrottled` stays quiet

#### Scenario: A core budget of 0.05

- **WHEN** the promtool case holds a `core` budget of 250 of 5,000 for the Service, beside a `code_search` budget at its normal low of 0.1
- **THEN** `RoadmapServiceGitHubThrottled` is quiet at the 9th minute and fires at the 10th minute with the job, the resource `core` and the severity `warning`

#### Scenario: A low budget of a stage Job

- **WHEN** the promtool case holds a `graphql` budget under 0.1 for the job `roadmap-stage`
- **THEN** `RoadmapServiceGitHubThrottled` fires with the job `roadmap-stage`

#### Scenario: Samples 15 minutes apart

- **WHEN** the promtool case holds a `core` budget of 250 of 5,000 for the Service with one sample each 15 minutes
- **THEN** `RoadmapServiceGitHubThrottled` is quiet at the 9th minute, fires at the 10th minute and still fires at the 40th minute with the severity `warning`

### Requirement: A gauge of a row pod is read as the value of the newest pod

Each rule and each panel that reads one of the 4 gauges that `metric-instruments` declares ("The row pod gauges are declared instruments") SHALL give the value of the pod that sent the last sample of the label group in the last hour. It SHALL NOT take the maximum over the pods.

#### Scenario: A later pod sends 0

- **WHEN** `promtool test rules` evaluates `repo_row_class:devops_cli_service_job_suspended:max` with 1 from one sweep pod and then 0 from a later sweep pod, for the same repository, row and class
- **THEN** the recorded value is 0

#### Scenario: Pods that report the same suspended row

- **WHEN** `promtool test rules` evaluates 4 sweep pods that in turn send 1 for the same row during 4 hours
- **THEN** `RoadmapServiceRowSuspended` is quiet at 175 minutes and fires at 185 minutes

### Requirement: Each alert on a row pod series has a case with the job of that pod

The promtool cases SHALL hold a firing case with raw series of `job="roadmap-sweep"` for `RoadmapServiceJobsFailing`, `RoadmapFixChecksJobWithoutResult`, `RoadmapServiceImplementConsecutiveFailures`, `RoadmapServiceRowSuspended` and `RoadmapProviderKeySpendLimit`, and one with `job="roadmap-metrics"` for `RoadmapServiceWebhookDeliveriesFailed`. Each alert SHALL also have a quiet case with `job="devops-cli"`.

#### Scenario: The six alerts fire for the series of their pods

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases
- **THEN** the command exits 0, and each of the six alerts fires in a case whose input holds only series of its pod

#### Scenario: The metrics row fails while another row succeeds

- **WHEN** `promtool test rules` evaluates errors of the row `metrics` with `job="roadmap-metrics"` beside successes of the row `watch` with `job="roadmap-sweep"`, both of `example/app`
- **THEN** `RoadmapServiceJobsFailing` fires with the row `metrics` after 30 minutes, and it does not fire for the row `watch`

### Requirement: An old success does not hold back the alert on the failed rows

`RoadmapServiceJobsFailing` SHALL read `repo_lane_row:devops_cli_service_jobs_total:increase1h` over the last 5 minutes. No pod sends 0 for a result that it did not count, so the recorded series of the successes ends 1 hour after the last success, and a longer range keeps its last value.

#### Scenario: The last success is 70 minutes old

- **WHEN** `promtool test rules` evaluates a row of `example/app` whose last success is at minute 10 and which counts an error each 20 minutes after it
- **THEN** `RoadmapServiceJobsFailing` is pending at minute 80, and it fires at minute 110

## REMOVED Requirements

### Requirement: A refused identity is critical and a low GitHub budget warns
**Reason**: `RoadmapServiceIdentityRefused` reads `devops_cli_service_identity_refused_total`, and only `RoundPause` writes it. No module of `src/` calls the methods of `RoundPause`, so the alert cannot fire (#11126).
**Migration**: The requirement "A low GitHub budget warns" holds the part on `RoadmapServiceGitHubThrottled`, which does not change. No alert tells of a refused identity until the row pods check it.

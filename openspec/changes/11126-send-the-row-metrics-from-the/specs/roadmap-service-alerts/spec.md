## MODIFIED Requirements

### Requirement: The roadmap Service has its own alert group

The rule group `roadmap-service` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL
hold the warning alerts `RoadmapServiceGitHubThrottled`, `RoadmapServiceJobsFailing`,
`RoadmapSweepStalled`, `RoadmapServiceRestarted`, `RoadmapServiceUnavailable`,
`RoadmapServiceGitHubRequestsHigh` and `RoadmapServiceModelRequestsHigh`, and promtool SHALL
accept them. It SHALL hold `RoadmapServiceIdentityRefused` and `RoadmapServiceRoundsFailing` no
more.

#### Scenario: promtool reads the rules

- **WHEN** `promtool check rules` runs over the alert rules of the values file
- **THEN** it accepts each expression and each annotation template, and the throttle alert holds the severity `warning`

#### Scenario: The two alerts of the series without a writer

- **WHEN** `promtool check rules` runs over the alert rules of the values file
- **THEN** the rules `RoadmapServiceIdentityRefused` and `RoadmapServiceRoundsFailing` are absent

### Requirement: Each selector names the Service

Each selector of a `devops_cli_` series in the group SHALL name the job of the pods that send it:
`job="roadmap-service"` for a Service series, `job="roadmap-sweep"` for a series of the sweep pods
and `job="roadmap-metrics"` for `devops_cli_service_webhook_delivery_failures`.
`RoadmapServiceGitHubThrottled` keeps its selector `job=~"roadmap-service|roadmap-stage"`.

#### Scenario: The selectors of the group

- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-service"`, `job="roadmap-sweep"` or, for
  `RoadmapServiceWebhookDeliveriesFailed`, `job="roadmap-metrics"`, and `RoadmapServiceGitHubThrottled`
  keeps `job=~"roadmap-service|roadmap-stage"`, each `kube_` selector uses `namespace="devops"`
  and `deployment="roadmap-service"` or `pod=~"roadmap-service-.+"`, and each `container_` selector
  uses `namespace="devops"`, and only `DevopsPodProcessesNearLimit` selects each pod of the
  namespace

#### Scenario: A workstation's series

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with the same series under `job="devops-cli"` or `job="kubernetes-pods"`
- **THEN** no alert of the group counts it

### Requirement: Failed jobs and a stalled sweep warn
`RoadmapServiceJobsFailing` SHALL fire with warning severity after 30 minutes when `repo_row:devops_cli_service_jobs_total:increase1h` is above 0 for `result="error"` with no `result="success"` for the same `repo` and `row`. `RoadmapSweepStalled` SHALL fire with warning severity when no reconcile sweep of a repository completed in 15 minutes and this state lasts for 25 minutes.

#### Scenario: A row whose new error series reaches 3
- **WHEN** `promtool test rules` evaluates a recorded error series of one repository and row that reaches 3 in the hour with no recorded success
- **THEN** `RoadmapServiceJobsFailing` fires with that repository and row after 30 minutes

#### Scenario: An error series of the sweep pods
- **WHEN** `promtool test rules` evaluates `devops_cli_service_jobs_total{job="roadmap-sweep"}` of
  one repository and row with `result="error"` that increases by 3 in the hour, and no success
- **THEN** `RoadmapServiceJobsFailing` fires after 30 minutes with that repository and row

#### Scenario: A sweep with no success for 40 minutes
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_sweep_last_success_timestamp_seconds` for `job="roadmap-sweep"` that has not advanced for 40 minutes
- **THEN** `RoadmapSweepStalled` fires with the repository and severity `warning`

### Requirement: A row that stays suspended warns
`RoadmapServiceRowSuspended` SHALL fire with warning severity after 3 hours while `repo_row_class:devops_cli_service_job_suspended:max` is above 0 for a `repo`, a `row` and a `class`, and its summary and description SHALL name the row, the repository and the class and end with `(docs/CLUSTER.md, Roadmap service)`. The recording rule SHALL read the value of the newest pod.

#### Scenario: A row that stays suspended
- **WHEN** `promtool test rules` evaluates the recorded gauge of the row `intake` with `class="provider"` at 1 for more than 3 hours
- **THEN** `RoadmapServiceRowSuspended` fires with the repository, the row and the class, and it is quiet before the 3 hours pass

#### Scenario: A row that runs again
- **WHEN** `promtool test rules` evaluates the recorded gauge of a row at 1 for 1 hour, then at 0
- **THEN** `RoadmapServiceRowSuspended` stays quiet

#### Scenario: A later pod sends a reset to 0
- **WHEN** `promtool test rules` evaluates a gauge of 1 from a pod of `roadmap-sweep` at the 5th
  minute and a gauge of 0 of the same `repo`, `row` and `class` from a later pod at the 30th minute
- **THEN** the recorded gauge is 0 from the 30th minute, and `RoadmapServiceRowSuspended` does not fire

#### Scenario: A class that changes
- **WHEN** `promtool test rules` evaluates the recorded gauge of a row with `class="provider"` at 1 for 1 hour, then with `class="ci_infra"` at 1 for 4 hours
- **THEN** `RoadmapServiceRowSuspended` fires with `class="ci_infra"` only

#### Scenario: A series of another job
- **WHEN** `promtool test rules` evaluates the gauge with `job="devops-cli"` or `job="kubernetes-pods"` at 1 in the case file of `roadmap-service-recording`
- **THEN** the recorded series is absent and no alert counts it

#### Scenario: The recording rule selects the sweep pods
- **WHEN** `promtool check rules` validates the rule `repo_row_class:devops_cli_service_job_suspended:max`
- **THEN** its selector is `job="roadmap-sweep"` and its expression holds the newest-pod read

### Requirement: The metrics row counts the failed deliveries of the hooks
Each time the metrics row runs, it SHALL read the App-wide delivery list `GET /app/hook/deliveries` with the App JWT, match failed deliveries to repositories by `repository_id` without detail reads, follow `Link` up to 10 pages until a delivery is older than the window start (last good read or 15 minutes), and send `devops_cli_service_webhook_delivery_failures` with `emit` by `repo` and `code`.

#### Scenario: Two refusals in the window
- **WHEN** the first read of a process finds two 403 App deliveries of the last 15 minutes, one 202 answer and one 403 answer from before the 15 minutes
- **THEN** the gauge of code `403` is 2 from the App-wide delivery list read

#### Scenario: Two hooks and an inactive hook
- **WHEN** failed App deliveries for two watched repositories carry codes 403, 502 and 504
- **THEN** the gauge counts each repository's failed App deliveries by code without reading per-repository hooks

#### Scenario: A gap longer than the window over two pages
- **WHEN** a read comes 30 minutes after the last good read, and the failed App deliveries since then fill one page and go on in the next
- **THEN** the read follows the link to the second page, counts each failed delivery since the last read, counts none from before it, and asks for no third page

#### Scenario: A read that fails
- **WHEN** a read fails between two good reads
- **THEN** the next read counts from the last good read

#### Scenario: A gap of hours
- **WHEN** the failed App deliveries since the last good read fill more than 10 pages
- **THEN** the read reads 10 pages and logs a warning

### Requirement: The gauge of failed deliveries follows the last read
A code that the last read of the repository set and this read does not find SHALL go to 0, sent with `emit`. A read that fails SHALL fail the row and SHALL leave the gauge at the value of the last read.

#### Scenario: The refusals end
- **WHEN** a read sets the code `403` to 2, and the next read finds no failed delivery
- **THEN** the gauge of code `403` is 0

#### Scenario: A refused read
- **WHEN** GitHub refuses the read of the hooks
- **THEN** the read raises `GitHubOperationError`, and the gauge keeps the value of the last read

### Requirement: Failed App deliveries warn
The rule group `roadmap-service-webhooks` SHALL hold the warning alert `RoadmapServiceWebhookDeliveriesFailed`, firing when `devops_cli_service_webhook_delivery_failures` of `job="roadmap-metrics"`, read with the value of the newest pod and added by `repo`, is above 5. Its description SHALL name the repository, the unresolved deliveries and the redeliver row, and end with `(docs/CLUSTER.md, Roadmap service)`.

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
- **WHEN** the gauge goes from 8, sent by one metrics pod, to 0, sent by the next metrics pod
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stops within one hour

#### Scenario: The description names the unresolved deliveries and the redeliver row
- **WHEN** `promtool test rules` evaluates 6 unresolved failed App deliveries of one repository
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` fires, and its annotation `description` holds `unresolved` and `redeliver`, and ends with `(docs/CLUSTER.md, Roadmap service)`

### Requirement: A spent provider key is critical
`RoadmapProviderKeySpendLimit` SHALL be an alert of the group `roadmap-service` with critical severity and no wait. It SHALL fire for a `repo` while, for the class `spend_limit`, `devops_cli_service_stage_jobs_total{job="roadmap-sweep"}` with `result="failed"` or `devops_cli_service_implement_failures_total{job="roadmap-sweep"}` increased in the last hour, or the newest pod's `devops_cli_service_job_suspended{job="roadmap-sweep"}` is above 0.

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

### Requirement: Three consecutive implement failures of one class warn
`RoadmapServiceImplementConsecutiveFailures` SHALL fire with the severity `warning` and no wait when the newest pod's `devops_cli_service_implement_consecutive_failures{job="roadmap-sweep"}` is 3 or more for one repository and one failure class. Its expression MUST NOT select or group by `pod` or `instance`.

#### Scenario: A count of 3 fires
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with the gauge at 3 for `repo="example/app"` and `class="plan_defect"`
- **THEN** the alert fires for that repository and class

#### Scenario: A count below 3 and a workstation stay quiet
- **WHEN** the promtool case holds a gauge of 2, a gauge of 0 and a series of `job="devops-cli"` at 5
- **THEN** the alert does not fire for them

#### Scenario: The series moves to a new pod
- **WHEN** a gauge of 3 from one sweep pod is followed by a gauge of 0 from a later sweep pod
- **THEN** the alert stops, and it fires again when a later pod sends 3

## ADDED Requirements

### Requirement: A low GitHub budget warns

`RoadmapServiceGitHubThrottled` SHALL fire with warning severity after 10 minutes while the
remaining GitHub budget of the resources `core` and `graphql` is under 0.1, and it SHALL NOT fire
on a throttle wait. It SHALL read each budget gauge with `last_over_time` over 30 minutes, so that
samples that are more than 5 minutes apart still hold the condition for the 10 minutes. The rule
and its selector stay as they are: the issue changes no budget alert.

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

### Requirement: A gauge of a short-lived row pod is read with the value of the newest pod

Each query, recording rule, alert and panel that reads a gauge of a short-lived row pod SHALL read
the sample with the newest timestamp of each label group, and SHALL NOT take the maximum over a
window of the series of several pods. The read SHALL be the expression of the design.

#### Scenario: A later pod sends a reset to 0

- **WHEN** `promtool test rules` evaluates a gauge of 1 from a pod at the 5th minute and a gauge
  of 0 of the same group from a later pod at the 30th minute
- **THEN** the query returns 0, while `max by (...) (last_over_time(...[1h]))` would return 1

#### Scenario: An old pod's value does not hold

- **WHEN** `promtool test rules` evaluates the alert `RoadmapServiceRowSuspended` on a group whose
  oldest pod sent 1 four hours ago and whose newest pod sent 0 ten minutes ago
- **THEN** the alert does not fire

## REMOVED Requirements

### Requirement: A refused identity is critical and a low GitHub budget warns
**Reason**: The alert `RoadmapServiceIdentityRefused` reads `devops_cli_service_identity_refused_total`, whose only writer is a method of `RoundPause` that no module of `src/` calls (#11126). The identity half of the requirement goes with the alert. The throttle half is unchanged, and it returns as the requirement `A low GitHub budget warns` because OpenSpec refuses a MODIFIED requirement that drops a scenario.
**Migration**: None. `RoadmapServiceIdentityRefused` goes from the group, from the row of `k8s/README.md` and from `docs/CLUSTER.md`; `RoadmapServiceGitHubThrottled` keeps its rule and its selector; the row pods check no identity refusal until the follow-up issue of the tasks is worked.

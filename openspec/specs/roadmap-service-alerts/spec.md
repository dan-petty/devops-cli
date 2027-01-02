# roadmap-service-alerts Specification

## Purpose
Defines the Prometheus alerts that watch the roadmap Service: a refused identity, GitHub throttles, failed jobs, stalled lanes, restarts, an unavailable replica, and the GitHub and model request volume, each over the series of the Service only.

## Requirements

### Requirement: The roadmap Service has its own alert group

The rule group `roadmap-service` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the critical alert `RoadmapSweepStalled` and the warning alerts `RoadmapServiceGitHubThrottled`, `RoadmapServiceJobsFailing`, `RoadmapServiceRestarted`, `RoadmapServiceUnavailable`, `RoadmapServiceGitHubRequestsHigh` and `RoadmapServiceModelRequestsHigh`, and promtool SHALL accept them.

#### Scenario: promtool reads the rules

- **WHEN** `promtool check rules` runs over the alert rules of the values file
- **THEN** it accepts each expression and each annotation template, the throttle alert holds the severity `warning`, and the stalled sweep alert holds the severity `critical`

### Requirement: Each selector names the Service

Each selector of a `devops_cli_` series in the group SHALL name the job of the pods that send it: `roadmap-service`, `roadmap-sweep`, each job `roadmap-.+` or, for `RoadmapServiceGitHubThrottled`, also `roadmap-stage`. Each kube-state-metrics selector SHALL have `namespace="devops"` and the deployment `roadmap-service` or its pods. Each cAdvisor selector SHALL have `namespace="devops"`. Only `DevopsPodProcessesNearLimit` selects each pod of the namespace.

#### Scenario: The selectors of the group

- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-service"`, `job="roadmap-sweep"`, for `RoadmapServiceGitHubThrottled` `job=~"roadmap-service|roadmap-stage"`, or, for `RoadmapServiceGitHubRequestsHigh` and `RoadmapServiceModelRequestsHigh`, `job=~"roadmap-.+"`, each `kube_` selector uses `namespace="devops"` and `deployment="roadmap-service"` or `pod=~"roadmap-service-.+"`, and each `container_` selector uses `namespace="devops"`

#### Scenario: A workstation's series

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with the same series under `job="devops-cli"` or `job="kubernetes-pods"`
- **THEN** no alert of the group counts it, and a `devops_cli_` selector names only a series that the Service or a row pod sends, the kube-state-metrics keeps, or cAdvisor gives for a pod of namespace `devops`

### Requirement: Each alert points to its runbook step

Each description in the group SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL say what to do for each alert.

#### Scenario: The README section

- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** each description points to the section, and the section names each alert

### Requirement: Failed jobs warn and a stalled sweep is critical
`RoadmapServiceJobsFailing` SHALL fire with warning severity after 30 minutes when `repo_lane_row:devops_cli_service_jobs_total:increase1h` is above 0 for `result="error"` with no `result="success"` for the same `repo` and `row` (#4574). `RoadmapSweepStalled` SHALL fire with critical severity when no reconcile sweep of a repository completed in 15 minutes and this state lasts for 25 minutes.

#### Scenario: A row whose new error series reaches 3
- **WHEN** `promtool test rules` evaluates a recorded error series of one repository and row that reaches 3 in the hour with no recorded success
- **THEN** `RoadmapServiceJobsFailing` fires with that repository and row after 30 minutes

#### Scenario: A sweep with no success for 40 minutes
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_sweep_last_success_timestamp_seconds` for `job="roadmap-sweep"` that has not advanced for 40 minutes
- **THEN** `RoadmapSweepStalled` fires with the repository and severity `critical`

### Requirement: Restarts and an unavailable replica warn

`RoadmapServiceRestarted` SHALL fire when the `service` container of the Service restarted in the last 10 minutes, keep `for: 0m`, and set a `reason` label and annotation from `kube_pod_container_status_last_terminated_reason` of the same namespace, pod and container, or `Unknown` when that series is absent. Its description SHALL say the restart count increased in the last 10 minutes. `RoadmapServiceUnavailable` SHALL fire when the deployment had an unavailable replica for 10 minutes.

#### Scenario: A restart
- **WHEN** `promtool test rules` evaluates a restart count of the `service` container that increased in the 10 minutes
- **THEN** `RoadmapServiceRestarted` fires with the pod and the termination reason

#### Scenario: A single restart resolves before the incident threshold
- **WHEN** `promtool test rules` evaluates one increment of the `service` container restart count at 1 minute and at 11 minutes after the increment with the `RoadmapServiceRestarted` rule of `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** `RoadmapServiceRestarted` fires at 1 minute and has no alert at 11 minutes

#### Scenario: The description names the 10-minute window
- **WHEN** `promtool test rules` evaluates one increment of the `service` container restart count at 1 minute after the increment
- **THEN** the `description` annotation of `RoadmapServiceRestarted` says `in the last 10 minutes`

#### Scenario: An OOMKilled restart
- **WHEN** `promtool test rules` evaluates a restart count increase of the `service` container with `kube_pod_container_status_last_terminated_reason` for reason `OOMKilled`
- **THEN** `RoadmapServiceRestarted` fires with the annotation `reason` set to `OOMKilled`

#### Scenario: An Error restart
- **WHEN** `promtool test rules` evaluates a restart count increase of the `service` container with `kube_pod_container_status_last_terminated_reason` for reason `Error`
- **THEN** `RoadmapServiceRestarted` fires with the annotation `reason` set to `Error`

#### Scenario: A Completed restart
- **WHEN** `promtool test rules` evaluates a restart count increase of the `service` container with `kube_pod_container_status_last_terminated_reason` for reason `Completed`
- **THEN** `RoadmapServiceRestarted` fires with the annotation `reason` set to `Completed`

#### Scenario: A restart with no last terminated reason series
- **WHEN** `promtool test rules` evaluates a restart count increase of the `service` container with no `kube_pod_container_status_last_terminated_reason` series
- **THEN** `RoadmapServiceRestarted` still fires with the annotation `reason` set to `Unknown`

#### Scenario: A rollout
- **WHEN** the deployment has no available replica for 4 minutes
- **THEN** `RoadmapServiceUnavailable` stays quiet

### Requirement: The webhook route has its own alert group
The rule group `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml`, separate from the group `roadmap-service`, SHALL hold the warning alerts `RoadmapServiceWebhookDeliveriesFailed` and `RoadmapServiceWebhookEventMissing`, and SHALL NOT hold an alert on `devops_cli_service_webhook_deliveries_total` with the outcome `rejected`. Each description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name each alert.

#### Scenario: The rule names the Service
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each selector of `devops_cli_service_webhook_deliveries_total` has `job="roadmap-service"`, and no alert rule selects `outcome="rejected"`

#### Scenario: The README section
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** each description points to the section, and the section names each alert

#### Scenario: A burst of rejected deliveries stays quiet
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` with the local rejection counter above 20 in 15 minutes and `devops_cli_service_webhook_delivery_failures` at zero
- **THEN** the command exits 0 and the case shows no firing series for `RoadmapServiceWebhooksRejected`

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

### Requirement: A refused web search warns
`RoadmapServiceWebSearchRefused` SHALL fire, by `backend` and `result`, when a search provider of the Service got HTTP 402 or 429 in the last hour in `devops_cli_web_searches_total` of the job `roadmap-service` or a `roadmap-` Job, also when its series started in the hour. The summary and the description SHALL name the provider.

#### Scenario: The first Firecrawl 402
- **WHEN** `promtool test rules` evaluates a new series of searches with the backend `firecrawl` and the result `402` and the value 1
- **THEN** `RoadmapServiceWebSearchRefused` fires with the backend `firecrawl` and the result `402`, and stays quiet once an hour passed with no new sample

#### Scenario: A refusal of another provider
- **WHEN** `promtool test rules` evaluates a new series with the backend `duckduckgo` and the result `429`
- **THEN** `RoadmapServiceWebSearchRefused` fires with the backend `duckduckgo`

#### Scenario: An older 402 series with no new refusal
- **WHEN** `promtool test rules` evaluates a 402 series that does not grow in the hour
- **THEN** `RoadmapServiceWebSearchRefused` stays quiet

#### Scenario: A 429 in the refine job
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml` with a 429 series of the job `roadmap-refine`
- **THEN** the command exits 0, and the case shows that `RoadmapServiceWebSearchRefused` fires with the backend and the result `429`

### Requirement: The item ages have their own alert group
The rule group `roadmap-service-items` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `RoadmapServiceItemStuck` and `RoadmapIssueTwoBranches`. promtool SHALL accept them. Each `devops_cli_` selector of the group SHALL name the job of the pod that sends its series: `job="roadmap-metrics"` or `job="roadmap-sweep"`. The descriptions SHALL point to the section "Roadmap service" of `docs/CLUSTER.md`. That section SHALL say what to do.

#### Scenario: The selectors of the group
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-metrics"` or `job="roadmap-sweep"` and names a series that the pod of that row sends

### Requirement: A stuck item warns and is named
`RoadmapServiceItemStuck` SHALL fire when the stalled item count of a repository and phase is above 0 for 1 hour. The rule SHALL read `devops_cli_roadmap_stalled_items{job="roadmap-metrics"}` of the newest metrics pod of the repository, because an ended pod keeps its value in the window. Its summary SHALL name the repository, the phase and the count of stalled items. Its description SHALL say that a parked item does not count and SHALL name `devops roadmap inbox --kind stalled`.

#### Scenario: Two pod series during a roll
- **WHEN** `promtool test rules` evaluates two series of 28 for one repository and phase
- **THEN** the alert fires with the value 28, and its summary names 28

#### Scenario: A Blocked item over a day
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` with a value above 0 for 1 hour
- **THEN** the alert fires and its summary names the count

#### Scenario: A Ready item with a plan
- **WHEN** `promtool test rules` evaluates stalled items in phase `planned` over 1 hour
- **THEN** the alert fires

#### Scenario: A Ready item with no plan
- **WHEN** `promtool test rules` evaluates stalled items at 0
- **THEN** the alert stays quiet

#### Scenario: Three parked planned items
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` at 0 and `devops_cli_roadmap_parked_items` at 3 for phase `planned` over 1 hour
- **THEN** the alert stays quiet

#### Scenario: An item under a day
- **WHEN** `promtool test rules` evaluates stalled items for under 1 hour
- **THEN** the alert stays quiet

#### Scenario: A series of another job
- **WHEN** `promtool test rules` evaluates the same series with `job="devops-cli"`
- **THEN** the alert stays quiet

#### Scenario: A series of the job of the Service
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` with `job="roadmap-service"` for 1 hour
- **THEN** the alert stays quiet

#### Scenario: An ended pod with a higher count
- **WHEN** `promtool test rules` evaluates 28 and 12 stalled items from two ended metrics pods, whose last samples are in the 30 minutes before the evaluation, and 4 from a newer metrics pod, of one repository and phase
- **THEN** the alert fires with the value 4

#### Scenario: A phase that has no item now
- **WHEN** `promtool test rules` evaluates 3 stalled items of phase `judged` from an ended metrics pod, and the newest metrics pod of the repository sends no series of that phase
- **THEN** the alert of phase `judged` ends at the first evaluation after the sample of the newest pod

### Requirement: The planner tools have their own alert group
The rule group `roadmap-service-tools` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `RoadmapServiceToolUnused` and `RoadmapToolErrorsRise`. The selectors of `RoadmapServiceToolUnused` SHALL match the job `roadmap-service` and each `roadmap-` Job, with `job=~"roadmap-service|roadmap-.+"`. Its description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name the alert.

#### Scenario: The selectors of the group
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each selector of `RoadmapServiceToolUnused` matches `roadmap-service` and each `roadmap-` Job

#### Scenario: The README section
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** the description points to the section, and the section names the alert

### Requirement: A tool that no run called in 7 days warns
`RoadmapServiceToolUnused` SHALL fire, by `tool` and `toolset`, when the calls of the tool in 7 days, of all outcomes and of all rows, are 0, the series of the tool has a sample in the 7 days before that window, and a Job of the job `roadmap-service` or of a `roadmap-` Job made runs with the same `toolset` in the 7 days. The summary SHALL name the tool and the toolset.

#### Scenario: A tool is not called while runs happen
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 for `repo_map`, a counter that grows for `read_file`, and a histogram of calls per run that grows, all of the same `toolset`
- **THEN** the alert fires for `repo_map` and not for `read_file`

#### Scenario: One row calls the tool and another row does not
- **WHEN** `promtool test rules` evaluates `write_file` with calls of the row `stage` and no call of the row `fix_checks`
- **THEN** the alert stays quiet

#### Scenario: No row calls the tool
- **WHEN** `promtool test rules` evaluates `write_file` with no call of the rows `stage` and `fix_checks`, and runs of both rows
- **THEN** one alert fires, with no `row` label

#### Scenario: No run happened
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 for one tool and a histogram of calls per run that does not grow
- **THEN** the alert stays quiet

#### Scenario: A series that starts in the 7 days
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 and starts 90 hours before the evaluation, and a histogram that grows
- **THEN** the alert stays quiet for that tool

#### Scenario: A tool with calls of one outcome
- **WHEN** `promtool test rules` evaluates a counter at 0 with `outcome` `ok` and a counter that grows with `outcome` `error`, for one tool
- **THEN** the alert stays quiet for that tool

#### Scenario: The same tool in the row implement
- **WHEN** `promtool test rules` evaluates the series of a tool and of its runs with `row` `implement`, and the tool has no call
- **THEN** the alert fires with no `row` label

#### Scenario: No run series exists
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 for one tool, and no series of calls per run exists
- **THEN** the alert stays quiet

#### Scenario: A tool of another toolset
- **WHEN** `promtool test rules` evaluates a counter at 0 for a tool of the toolset `extended`, and runs of the toolset `base` only
- **THEN** the alert stays quiet for that tool

#### Scenario: A series of another job
- **WHEN** `promtool test rules` evaluates the same series with `job="devops-cli"`
- **THEN** the alert stays quiet

#### Scenario: A tool of the implement and fix-checks Jobs
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 for one tool and a histogram of calls per run that grows, with `job="roadmap-implement"` and then with `job="roadmap-fix-checks"`
- **THEN** the alert fires for each of the two Jobs

#### Scenario: A call of an alternatives Job
- **WHEN** `promtool test rules` evaluates a counter at 0 of the job `roadmap-service` and a counter of the job `roadmap-alternatives` that grows, for one tool
- **THEN** the alert stays quiet for that tool

### Requirement: No alternatives search with unchecked items warns
`RoadmapServiceAlternativesNotSearching` SHALL fire, by `repo`, after 1 hour in which `devops_cli_roadmap_alternatives_unchecked_items{job="roadmap-sweep"}` of the newest sweep pod in 7 days is above 0 and no job `roadmap-service` or `roadmap-` Job has sent a web search in 3 days, of any `backend` and `result`, also when no search series exists. The count of searches SHALL add the first value of a series that starts in the 3 days. The summary SHALL name the repository and the count of items.

#### Scenario: Three days with no search
- **WHEN** `promtool test rules` evaluates a gauge of 2 for `example/app`, a `402` series that does not grow, and no `ok` series
- **THEN** the alert fires with `repo` `example/app`, and the summary names `example/app` and 2 items

#### Scenario: No search series at all
- **WHEN** `promtool test rules` evaluates a gauge of 2 for `example/app` and no search series
- **THEN** the alert fires with `repo` `example/app`

#### Scenario: A search in the window
- **WHEN** `promtool test rules` evaluates a gauge of 2 and an `ok` search 1 day before the evaluation
- **THEN** the alert stays quiet

#### Scenario: A series that starts in the window
- **WHEN** `promtool test rules` evaluates a gauge of 2 and a new `ok` series whose first value is 3, 10 hours before the evaluation
- **THEN** the alert stays quiet

#### Scenario: No unchecked items
- **WHEN** `promtool test rules` evaluates a gauge of 0 and no search series
- **THEN** the alert stays quiet

#### Scenario: A search of another job
- **WHEN** `promtool test rules` evaluates a gauge of 2 for `example/app` and searches of the job `devops-cli` that grow
- **THEN** the alert fires with `repo` `example/app`

#### Scenario: An old gauge
- **WHEN** `promtool test rules` evaluates a gauge whose last sample is 180 hours old, and no search series
- **THEN** the alert stays quiet, and it fires when the last sample is 100 hours old

#### Scenario: Searches only in the alternatives job
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/roadmap_service_activity_hourly_tests.yaml` that records searches only for the job `roadmap-alternatives` over 3 days
- **THEN** the command exits 0, and the case shows that `RoadmapServiceAlternativesNotSearching` does not fire

#### Scenario: Searches only in the refine job
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/roadmap_service_activity_hourly_tests.yaml` that records searches only for the job `roadmap-refine` over 3 days
- **THEN** the command exits 0, and the case shows that `RoadmapServiceAlternativesNotSearching` does not fire

#### Scenario: No search in 3 days in any roadmap job
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/roadmap_service_activity_hourly_tests.yaml` with no search series of the job `roadmap-service` or a `roadmap-` Job over 3 days
- **THEN** the command exits 0, and the case shows that `RoadmapServiceAlternativesNotSearching` fires with the repository

#### Scenario: An ended sweep pod with more items
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case that evaluates 9 unchecked items of `example/app` from an ended sweep pod, 7 from a second ended sweep pod and 2 from the newest sweep pod, with no web search
- **THEN** the command exits 0, and the alert fires with 2 open items

#### Scenario: The newest sweep pod finds no unchecked item
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case that evaluates 5 unchecked items of `example/app` from an ended sweep pod and 0 from the newest sweep pod, with no web search
- **THEN** the command exits 0, and the alert stays quiet, though the ended pod reported 5

#### Scenario: A sample between two steps of the subquery
- **WHEN** `promtool test rules` evaluates 9 unchecked items from an ended sweep pod, and the newest sweep pod sends 0 at a minute that is no multiple of 5
- **THEN** the alert ends at the evaluation of that minute, and not at the next step of the subquery

### Requirement: The memory alert warns before the limit
The rule group `roadmap-service` SHALL hold the warning alert `RoadmapServiceMemoryNearLimit`. It SHALL fire after 10 minutes when the working set of container `service` of a pod `roadmap-service-.+` in namespace `devops` is above 85% of the memory limit of that container. Its description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name the alert and say what to do.

#### Scenario: The working set stays above 85% of the limit
- **WHEN** `promtool test rules` evaluates a working set at 90% of the limit for 20 minutes
- **THEN** `RoadmapServiceMemoryNearLimit` fires with the pod, and it does not fire at the 12th minute, before the wait ends.

#### Scenario: Another namespace or container
- **WHEN** `promtool test rules` evaluates a working set at 99% of the limit for another container of the pod, or for a pod of another namespace
- **THEN** no alert fires for it.

### Requirement: A row that stays suspended warns
`RoadmapServiceRowSuspended` SHALL be an alert of the group `roadmap-service` with warning severity. It SHALL fire after 3 hours while `repo_row_class:devops_cli_service_job_suspended:max` of the group `roadmap-service-recording` is above 0 for a `repo`, a `row` and a `class`, and its summary and description SHALL name the row, the repository and the class. Its description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name the alert and say what to check.

#### Scenario: A row that stays suspended
- **WHEN** `promtool test rules` evaluates the recorded gauge of the row `intake` with `class="provider"` at 1 for more than 3 hours
- **THEN** `RoadmapServiceRowSuspended` fires with the repository, the row and the class, and it is quiet before the 3 hours pass

#### Scenario: A row that runs again
- **WHEN** `promtool test rules` evaluates the recorded gauge of a row at 1 for 1 hour, then at 0
- **THEN** `RoadmapServiceRowSuspended` stays quiet

#### Scenario: A class that changes
- **WHEN** `promtool test rules` evaluates the recorded gauge of a row with `class="provider"` at 1 for 1 hour, then with `class="ci_infra"` at 1 for 4 hours
- **THEN** `RoadmapServiceRowSuspended` fires with `class="ci_infra"` only

#### Scenario: A series of another job
- **WHEN** `promtool test rules` evaluates the gauge with `job="devops-cli"` or `job="kubernetes-pods"` at 1 in the case file of `roadmap-service-recording`
- **THEN** the recorded series is absent and no alert counts it

### Requirement: The metrics row counts the failed deliveries of the hooks
Each time the metrics row runs, it SHALL read the App-wide delivery list `GET /app/hook/deliveries` with the App JWT, match failed deliveries to repositories by `repository_id` without detail reads, follow `Link` up to 10 pages until a delivery is older than the window start (last good read or 15 minutes), and set `devops_cli_service_webhook_delivery_failures` by `repo` and `code` to the unresolved failed deliveries.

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

### Requirement: An issue with two branches fires an alert
The rule group `roadmap-service-items` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alert `RoadmapIssueTwoBranches`. It SHALL fire when `devops_cli_roadmap_issue_branches{job="roadmap-sweep"}` of the newest sweep pod of the repository is above 1 for an issue for 1 hour, with the labels `repo` and `issue`. Its expression MUST NOT select or group by `pod` or `instance`.

#### Scenario: Promtool rule test
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs the promtool rule test with 2 branches of one issue for 1 hour and 1 branch of another issue
- **THEN** the check passes, the alert fires for the first issue after 1 hour and not before, and it stays quiet for the second

#### Scenario: An ended sweep pod with more branches
- **WHEN** `promtool test rules` evaluates 2 branches of issue 5026 and 3 of issue 5027 from an ended sweep pod, and 2 branches of issue 5027 and no series of issue 5026 from the newest sweep pod
- **THEN** at the first evaluation after the sample of the newest pod, the alert fires for issue 5027 with 2 branches and not for issue 5026

### Requirement: The process alert warns before the pod limit
The rule group `roadmap-service` SHALL hold the warning alert `DevopsPodProcessesNearLimit`. It SHALL fire when the tasks of a pod in namespace `devops` stay above 50% of the process limit of that pod for 15 minutes. It SHALL read the pod cgroup series of `container_threads` and `container_threads_max`, and SHALL not count a pod whose limit is 0.

#### Scenario: The tasks stay above half of the limit
- **WHEN** `promtool test rules` evaluates a pod that holds 3072 of its 4096 tasks from the 6th minute
- **THEN** `DevopsPodProcessesNearLimit` fires with the namespace and the pod at the 25th minute, and it does not fire at the 12th or the 20th minute

#### Scenario: A container series, a pause series, a pod below half, a pod with no limit, or another namespace
- **WHEN** `promtool test rules` evaluates a container series or a pause container series near the limit, a pod cgroup at 45% of its limit, a pod cgroup with a limit of 0, or a pod of another namespace
- **THEN** no alert fires for it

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

### Requirement: A refused Job create has a critical alert
The rule group `roadmap-service` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the critical alert `RoadmapServiceJobCreateRefused` with the expression `max by (row, repo) (devops_cli_service_job_create_refused{job="roadmap-service"}) > 0`, `for: 0m`, and a description that tells to read the message in the Service log and to compare the Job with the policy.

#### Scenario: promtool reads the rule
- **WHEN** `promtool check rules` runs over the alert rules of the values file
- **THEN** it accepts the rule `RoadmapServiceJobCreateRefused`, and the series of its expression is one that the Service sends

### Requirement: The metrics row counts only unresolved failed deliveries
The metrics row SHALL count a failed App webhook delivery in `devops_cli_service_webhook_delivery_failures` only when the App-wide list holds no delivery of the same `guid` at a newer position with a 2xx status code. A failed delivery whose `guid` has a 2xx answer at an older position only SHALL count.

#### Scenario: A later 2xx answer resolves a failed delivery
- **WHEN** the App-wide list of the window holds a failed 403 delivery of `example/app` with the `guid` `g1`, a failed 403 delivery of `example/app` with the `guid` `g2`, and a later 202 delivery with the `guid` `g2`
- **THEN** `report_delivery_failures` sets the gauge `devops_cli_service_webhook_delivery_failures` of `example/app` and code `403` to 1, and returns `{"403": 1}`

#### Scenario: A newer failure follows an earlier 2xx answer
- **WHEN** the App-wide list of the window holds a 202 delivery of `example/app` with the `guid` `g1` and a later failed 502 delivery of `example/app` with the `guid` `g1`
- **THEN** `report_delivery_failures` sets the gauge of `example/app` and code `502` to 1

### Requirement: The stuck alert description names a throttle wait
The description of `RoadmapServiceItemStuck` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that an item that waits behind the stage or implement limit does not count. It SHALL still say that a parked item does not count and SHALL name `devops roadmap inbox --kind stalled`.

#### Scenario: A throttle wait at zero
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` at 0 for phase `ready` over 1 hour while an item waits behind the stage limit
- **THEN** the alert stays quiet, and the rule description says that a parked item and a throttle wait do not count

### Requirement: The stuck alert description names an open dependency
The description of `RoadmapServiceItemStuck` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that an item with an open dependency does not count. The rule expression, `for` duration and severity SHALL stay unchanged.

#### Scenario: An item with an open dependency at zero
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` at 0 for phase `ready` over 1 hour while an item names an open dependency
- **THEN** the alert stays quiet, and the rule description says that an item with an open dependency does not count

### Requirement: The failed delivery alert description names the route
The description of `RoadmapServiceWebhookDeliveriesFailed` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that the Cloudflare edge refuses before the route. It SHALL NOT name `RoadmapServiceWebhooksRejected`.

#### Scenario: The firing case asserts the description
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool firing case of `RoadmapServiceWebhookDeliveriesFailed`
- **THEN** the command exits 0 and the `description` annotation of the firing series holds `the route` and does not hold `RoadmapServiceWebhooksRejected`

### Requirement: The stalled sweep alert reads the configured repositories
`RoadmapSweepStalled` SHALL read each repository that has a series of `devops_cli_service_triggers_total` for `job="roadmap-service"`, but not the name `other`. It SHALL fire when such a repository has no success time that is less than 15 minutes old, and this state lasts for 25 minutes. The length of a stall SHALL NOT end the alert. It SHALL read no time of a maintenance pause, because a sweep during the pause runs its rows and sends its success time.

#### Scenario: A stall of more than 1 day
- **WHEN** `promtool test rules` evaluates a sweep that completes at minute 0 and again at minute 1565, with no sample between
- **THEN** `RoadmapSweepStalled` is quiet at minute 35, fires at minutes 40 and 1560, and is quiet at minute 1570

#### Scenario: A repository with no sweep and a removed repository
- **WHEN** `promtool test rules` evaluates a repository with a trigger series and no success time, and a repository with an old success time and no trigger series
- **THEN** `RoadmapSweepStalled` fires at minute 25 for the first repository only

#### Scenario: The first minutes after a deployment
- **WHEN** `promtool test rules` evaluates a trigger series from minute 0 and a first success time at minute 25
- **THEN** `RoadmapSweepStalled` is quiet at minutes 20, 25 and 35

#### Scenario: A maintenance pause of more than 1 day
- **WHEN** `promtool test rules` evaluates sweeps that send a success time each 5 minutes in a pause until minute 1500, and no sweep after it
- **THEN** `RoadmapSweepStalled` is quiet at minutes 60 and 1535, and fires at minute 1540

#### Scenario: Healthy sweeps and a delivery of an unlisted repository
- **WHEN** `promtool test rules` evaluates complete sweeps of a repository from three pods, and a trigger series with the name `other`
- **THEN** `RoadmapSweepStalled` is quiet at minutes 30, 60 and 90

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

### Requirement: An old success does not hold back the alert on the failed rows

`RoadmapServiceJobsFailing` SHALL read `repo_lane_row:devops_cli_service_jobs_total:increase1h` over the last 5 minutes. No pod sends 0 for a result that it did not count, so the recorded series of the successes ends 1 hour after the last success, and a longer range keeps its last value.

#### Scenario: The last success is 70 minutes old

- **WHEN** `promtool test rules` evaluates a row of `example/app` whose last success is at minute 10 and which counts an error each 20 minutes after it
- **THEN** `RoadmapServiceJobsFailing` is pending at minute 80, and it fires at minute 110

### Requirement: No rule selects the Service's job for a series that only a row pod sends
No rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL select `job="roadmap-service"` alone for a series that only a pod of a Workflow `roadmap-<name>` sends.

#### Scenario: The 4 series of row pods leave the job of the Service
- **WHEN** `grep -o 'devops_cli_[a-z_]*{job="roadmap-service"' k8s/devops/monitoring/prometheus-rules-values.yaml | sort -u` lists the `devops_cli_` series that the rules select with the job of the Service
- **THEN** the list holds no `devops_cli_roadmap_stalled_items`, no `devops_cli_roadmap_issue_branches`, no `devops_cli_roadmap_alternatives_unchecked_items` and no `devops_cli_page_text_fetches_total`, and it holds the 4 names `devops_cli_service_budget_limit_requests`, `devops_cli_service_job_create_refused`, `devops_cli_service_triggers_total` and `devops_cli_service_webhook_deliveries_total`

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

### Requirement: The alert on the failed rows leads to the error
The description of `RoadmapServiceJobsFailing` SHALL give a Loki query that finds the exported record with the error of the failed row, for a row of `devops roadmap sweep` and for the row `metrics` of `devops roadmap metrics`. The query SHALL NOT filter on a key `row`, because no log line has it. A row of the alert tables in `docs/CLUSTER.md` and `k8s/README.md` SHALL name a Loki query, and not the pod log, for a record that only the OpenTelemetry handler sends.

#### Scenario: The alert names the failed row in its query
- **WHEN** `promtool test rules` evaluates `RoadmapServiceJobsFailing` of `k8s/devops/monitoring/prometheus-rules-values.yaml` for the row `refine` of `example/app`
- **THEN** the description holds `{service_name=~"roadmap-sweep|roadmap-metrics"} |~ "^The (row )?refine of [^ ]+ (failed|ended)" | repo="example/app"`

#### Scenario: The query finds a failed row of the sweep
- **WHEN** a live check runs the query of the alert in the Loki of the cluster for a row and a repository that failed in the time range
- **THEN** it finds each record of the failure, with the error, also when the failure ended the run

#### Scenario: The query finds a failed metrics run
- **WHEN** a live check runs the query of the alert in the Loki of the cluster for the row `metrics` of a repository whose metrics run failed in the time range
- **THEN** it finds the record in the stream `roadmap-metrics`, with the error

#### Scenario: A suspended row has its record in Loki
- **WHEN** a live check runs the query of the row `RoadmapServiceRowSuspended` of `docs/CLUSTER.md` in the Loki of the cluster for a repository with a row that was suspended in the time range
- **THEN** it finds the record with the causes and the retry time

### Requirement: A store with no sentinel fires the stalled sweep alert
A sweep that finds no sentinel in `valkey-roadmap` SHALL end with exit 75, start no row and send no success time. `RoadmapSweepStalled` SHALL then fire with critical severity for each configured repository, until a sweep completes.

#### Scenario: A sweep with no sentinel
- **WHEN** `uv run pytest tests/commands/test_roadmap_sweep_guards.py -k no_sentinel` runs `devops roadmap sweep` on a store with no sentinel
- **THEN** the run ends with exit 75, starts no row and sends no success time

#### Scenario: An outage of 18 hours
- **WHEN** `promtool test rules` evaluates two configured repositories with no success time after minute 0
- **THEN** `RoadmapSweepStalled` is quiet at minute 35, and fires with severity `critical` for both repositories at minutes 40 and 1095

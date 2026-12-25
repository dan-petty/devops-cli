# Spec Delta

## MODIFIED Requirements

### Requirement: The item ages have their own alert group
The rule group `roadmap-service-items` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `RoadmapServiceItemStuck` and `RoadmapIssueTwoBranches`. promtool SHALL accept them. Each `devops_cli_` selector of the group SHALL name the job of the pod that sends its series: `job="roadmap-metrics"` or `job="roadmap-sweep"`.

#### Scenario: The selectors of the group
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-metrics"` or `job="roadmap-sweep"` and names a series that the pod of that row sends

### Requirement: A stuck item warns and is named
`RoadmapServiceItemStuck` SHALL fire when the stalled item count of a repository and phase is above 0 for 1 hour. The rule SHALL read `devops_cli_roadmap_stalled_items{job="roadmap-metrics"}` of the newest metrics pod of the group, and SHALL NOT take the maximum over the pods: an ended pod keeps its value in the window. Its description SHALL say that a parked item does not count and SHALL name `devops roadmap inbox --kind stalled`.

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
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case that evaluates at 90m 28 from an ended metrics pod whose last sample is at 65m, 12 from a second ended metrics pod whose last sample is at 75m and 4 from a newer metrics pod that runs to 90m, of one repository and phase, so the two ended pods are in the 30-minute window `[60m, 90m]` of the rule
- **THEN** the command exits 0, the alert fires with the value 4, and the two ended pods do not fire or hold the alert: a `max by (repo, phase) (last_over_time(...[30m]))` over the same series gives 28

### Requirement: An issue with two branches fires an alert
The rule group `roadmap-service-items` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alert `RoadmapIssueTwoBranches`. It SHALL fire when `devops_cli_roadmap_issue_branches{job="roadmap-sweep"}` of the newest sweep pod of a repository and issue is above 1 for 1 hour, with the labels `repo` and `issue`. Its expression MUST NOT select or group by `pod` or `instance`.

#### Scenario: Promtool rule test
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs the promtool rule test with 2 branches of one issue for 1 hour and 1 branch of another issue
- **THEN** the check passes, the alert fires for the first issue after 1 hour and not before, and it stays quiet for the second

#### Scenario: An ended sweep pod with more branches
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case that evaluates at 90m 3 branches of issue 5027 from an ended sweep pod whose last sample is at 65m and 2 branches of issue 5027 from the newest sweep pod that runs from 66m to 90m, so the ended pod is in the 30-minute window `[60m, 90m]` of the rule
- **THEN** the command exits 0, the alert fires with 2 branches, and the ended pod does not hold it: a `max by (repo, issue) (last_over_time(...[30m]))` over the same series gives 3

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
- **THEN** the command exits 0, the alert fires with 2 open items, and the ended pods do not hold it

#### Scenario: The newest sweep pod finds no unchecked item
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case that evaluates 5 unchecked items of `example/app` from an ended sweep pod and 0 from the newest sweep pod, with no web search
- **THEN** the command exits 0, and the alert stays quiet, though the ended pod reported 5

### Requirement: Each alert on a row pod series has a case with the job of that pod
The promtool cases SHALL hold a firing case with raw series of the job of the pod that sends each series, for the 10 alerts named in the scenarios, and a quiet case with `job="devops-cli"` for each. A firing case of a series that a row pod sends SHALL NOT give that series only `job="roadmap-service"`. Each of the four alerts of this change SHALL hold a quiet case whose row-pod series carries only `job="roadmap-service"`, and the alert SHALL stay quiet in that case.

#### Scenario: The six alerts fire for the series of their pods
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases
- **THEN** the command exits 0, and each of the six alerts fires in a case whose input holds only series of its pod

#### Scenario: The metrics row fails while another row succeeds
- **WHEN** `promtool test rules` evaluates errors of the row `metrics` with `job="roadmap-metrics"` beside successes of the row `watch` with `job="roadmap-sweep"`, both of `example/app`
- **THEN** `RoadmapServiceJobsFailing` fires with the row `metrics` after 30 minutes, and it does not fire for the row `watch`

#### Scenario: The 4 further alerts fire for the series of their pods
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, `roadmap_service_activity_hourly_tests.yaml` and `browser_tests.yaml`
- **THEN** the command exits 0, `RoadmapServiceItemStuck` fires with `job="roadmap-metrics"`, `RoadmapIssueTwoBranches` and `RoadmapServiceAlternativesNotSearching` fire with `job="roadmap-sweep"`, and `PageTextFetchesFailing` fires in a case with only `job="roadmap-alternatives"` and in a case with only `job="roadmap-refine"`

#### Scenario: The rules of today fail on the new cases
- **WHEN** the new cases of `RoadmapServiceItemStuck`, `RoadmapIssueTwoBranches`, `RoadmapServiceAlternativesNotSearching` and `PageTextFetchesFailing` run against a selector that names only `job="roadmap-service"`
- **THEN** no alert of those four fires in its case

## ADDED Requirements

### Requirement: No rule selects the Service's job for a series that only a row pod sends
No rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL select `job="roadmap-service"` for a series that only a pod of a Workflow `roadmap-<name>` sends. The 7 metrics that a selector of the file reads with `job="roadmap-service"` are series that the Service pod sends or serves, and they keep the selector.

#### Scenario: The 4 series of row pods leave the job of the Service
- **WHEN** `grep -o 'devops_cli_[a-z_]*{job="roadmap-service"' k8s/devops/monitoring/prometheus-rules-values.yaml | sort -u` lists the `devops_cli_` series that the rules select with the job of the Service
- **THEN** the list holds no `devops_cli_roadmap_stalled_items`, no `devops_cli_roadmap_issue_branches`, no `devops_cli_roadmap_alternatives_unchecked_items` and no `devops_cli_page_text_fetches_total`, and it holds the 5 names `devops_cli_service_budget_limit_requests`, `devops_cli_service_job_create_refused`, `devops_cli_service_state_unkept`, `devops_cli_service_triggers_total` and `devops_cli_service_webhook_deliveries_total`

#### Scenario: The census count of the rules file
- **WHEN** the census over `k8s/devops/monitoring/prometheus-rules-values.yaml` lists each metric that a selector reads with `job="roadmap-service"`
- **THEN** the count is 7: `devops_cli_service_budget_limit_requests`, `devops_cli_service_job_create_refused`, `devops_cli_service_state_unkept`, `devops_cli_service_triggers_total`, `devops_cli_service_webhook_deliveries_total`, `scrape_samples_scraped` and `up`

## MODIFIED Requirements

### Requirement: The Service's activity has its own alert group
The rule group `roadmap-service-activity` SHALL hold these warning alerts in `k8s/devops/monitoring/prometheus-rules-values.yaml`: `RoadmapServiceGitHubWritesHigh`, `RoadmapServiceSelfDeliveriesHigh`, `RoadmapServiceWebSearchRefused` and `RoadmapServiceAlternativesNotSearching`. Each selector SHALL select only `roadmap-service` or a `roadmap-` Job, and each `devops_cli_web_searches_total` selector SHALL use `job=~"roadmap-service|roadmap-.+"`. Each description SHALL point to `docs/CLUSTER.md`.

#### Scenario: The selectors of the group
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each `devops_cli_` selector uses `job="roadmap-service"`, `job=~"roadmap-service|roadmap-stage"` or `job=~"roadmap-service|roadmap-.+"`, and each selector of `devops_cli_web_searches_total` uses `job=~"roadmap-service|roadmap-.+"`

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

### Requirement: No alternatives search with unchecked items warns
`RoadmapServiceAlternativesNotSearching` SHALL fire, by `repo`, after 1 hour in which the last value of `devops_cli_roadmap_alternatives_unchecked_items` in 7 days is above 0 and no job `roadmap-service` or `roadmap-` Job has sent a web search in 3 days, of any `backend` and `result`, also when no search series exists. The count of searches SHALL add the first value of a series that starts in the 3 days. The summary SHALL name the repository and the count of items.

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

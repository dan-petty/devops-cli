## ADDED Requirements

### Requirement: A row pod counter is read with an anchored range
Each `increase()` and each `rate()` of a row pod counter in a dashboard panel, in `roadmap/project_review/catalog.yaml` or in `roadmap/project_review/sre_signals.py` SHALL use an `anchored` range, so that a pod with the samples 0 and N counts as N. The row pod counters are the 7 counters that `metric-instruments` declares ("The row pod counters are declared instruments").

#### Scenario: Two sweep pods in a count panel
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs the case of "Failures: implement failures by class in the range" over two sweep pods that each send 0 and then 1 for the class `test`
- **THEN** the panel shows 2, and not 3

#### Scenario: The tokens of one delivered Job
- **WHEN** the same command runs the case of "Implement: tokens spent in the range" over one sweep pod that sends 0 and then 1,200
- **THEN** the panel shows 1,200, and not 1,800

#### Scenario: Two sweep pods in a review fact
- **WHEN** `uv run pytest tests/roadmap/project_review/test_review_catalog.py` runs the query of `prometheus.implement_failures` over the same two sweep pods
- **THEN** the fact is 2

#### Scenario: A query with a bare range
- **WHEN** `uv run pytest tests/telemetry/test_row_pod_series.py` reads each panel of `k8s/devops/dashboards/`, each fact and each template
- **THEN** it finds a range of each of the 7 counters, and it fails with the name of the query when a range is not `anchored`

### Requirement: An event count of an SLO is read with an anchored range
The project review, the error budget read and the incident step SHALL count the events of an SLO with the query of its Sloth spec, in which each `increase()` range is `anchored` and each other range is as in the file. The spec file SHALL keep the bare range, because Sloth refuses the modifier.

#### Scenario: The runs of 14 sweep pods
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k event_count_query` runs the filled total query of the rounds SLO over 14 sweep pods of one repository and row that each send 0 and then 1
- **THEN** the count is 14, and not 21

#### Scenario: One failed run
- **WHEN** the same command runs the filled error query over the same pods, of which one sends `result="error"`
- **THEN** the count is 1, and not 1.5

#### Scenario: An SLO of another range function
- **WHEN** the same command fills the queries of `runner-jobs-duration.yaml`, which use `last_over_time()`
- **THEN** the queries hold no `anchored`

#### Scenario: The queries that the readers send
- **WHEN** `uv run pytest tests/commands/test_roadmap_step_incident.py tests/roadmap/project_review/test_review_sre.py` reads each SLO query that goes to Prometheus
- **THEN** each `increase()` range in it is `anchored`

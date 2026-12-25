# job-counter-panels Specification

## Purpose

How a dashboard panel that counts the Job series of a counter reads each series once: a series that starts inside the range counts its last value, and an older series counts its growth, so the panel overcounts no short Job run and loses no first count.

## Requirements

### Requirement: A Job count panel counts a short Job series once
Each query of a dashboard panel that counts `devops_cli_command_total` or `devops_cli_roadmap_stage_total` SHALL read a series with no sample before the range with `last_over_time()` and a series with a sample before the range with `increase()`, so a series with the samples 0 and 1 counts as 1.

#### Scenario: A series with the samples 0 and 1 counts once
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` runs the case of a Job count panel over a series with the samples 0 and 1 in the range and no sample before it
- **THEN** the panel counts 1 for that series

#### Scenario: A series with a sample before the range keeps its increase
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` runs the case of a Job count panel over a series that holds a sample before the range
- **THEN** the panel counts the value of `increase()` for that series

### Requirement: Each Job count panel query holds the form
The query of `Traffic: calls of each command in the range` A, `Commands: calls, errors and latency in the range` A, B and C, `Plans per Day` A, B and C, `Outcomes: plan PRs per day by repository` A, B and C, and `Outcomes: tokens per plan PR` A SHALL read a series with `last_over_time()` when it holds no sample before the range and with `increase()` when it holds one.

#### Scenario: The census finds no query with an unguarded increase
- **WHEN** `uv run python -c "import glob, json, re, sys; p = re.compile(r'increase\(devops_cli_(command_total|roadmap_stage_total)\{'); w = lambda ps: [t for pn in ps for t in (pn.get('targets') or []) + w(pn.get('panels') or [])]; rows = [t['expr'] for f in glob.glob('k8s/devops/dashboards/*.json') for t in w(json.load(open(f))['panels']) if p.search(t.get('expr', ''))]; bad = [e for e in rows if 'unless last_over_time(' not in e]; print(len(rows), len(bad)); sys.exit(0 if rows and not bad else 1)"` runs
- **THEN** it prints `11 0` and exits 0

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

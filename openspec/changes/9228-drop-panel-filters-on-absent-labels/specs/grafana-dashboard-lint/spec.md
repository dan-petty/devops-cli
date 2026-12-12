# Spec Delta

## ADDED Requirements

### Requirement: The live lint reports a matcher on an absent label

`devops grafana dashboards lint --live` SHALL read the label names of each `devops_cli_` metric of a Prometheus target from `GET /api/v1/labels` with `match[]` set to the metric name and `start` 7 days before now. It SHALL report each `=` or `=~` matcher on a label name that the response does not hold, and the finding SHALL name the dashboard, the panel, the metric and the label.

#### Scenario: A panel matcher on an absent label

- **WHEN** `uv run pytest tests/grafana/test_dashboards_live_label.py -k absent_label` runs the lint with `--live` on a test dashboard whose panel selects `devops_cli_upstream_service_status{repo="$repo"}`, against the `web` HTTP fake that returns `job` and `service` for the metric, with the clock pinned
- **THEN** the lint reports one finding that names the dashboard, the panel, the metric `devops_cli_upstream_service_status` and the label `repo`, and the recorded request has `match[]` set to the metric and `start` 7 days before the pinned clock

### Requirement: The live lint accepts a returned label and a negative matcher

The live lint SHALL report no finding for a matcher on a label name that the response holds, and SHALL report no finding for a `!=` or `!~` matcher.

#### Scenario: A panel that filters a returned label and excludes a value

- **WHEN** `uv run pytest tests/grafana/test_dashboards_live_label.py -k returned_label` runs with a test dashboard whose panel selects `devops_cli_upstream_service_status{job="$job",service="github",service!="none"}` and the `web` HTTP fake returns `job` and `service`
- **THEN** the lint reports no finding and the command exits 0

### Requirement: The live lint skips a metric with no series

The live lint SHALL report no finding for a metric whose label names response is empty in the window.

#### Scenario: A metric with no series gives no finding

- **WHEN** `uv run pytest tests/grafana/test_dashboards_live_label.py -k no_series` runs with the `web` HTTP fake returning an empty label list for the metric
- **THEN** the lint reports no finding and the command exits 0

### Requirement: The live lint sends one request for each metric

The live lint SHALL send one `GET /api/v1/labels` request for each distinct `devops_cli_` metric of the dashboards, and no request for a metric that no panel selects.

#### Scenario: Two panels select the same metric

- **WHEN** `uv run pytest tests/grafana/test_dashboards_live_label.py -k one_request_for_each_metric` runs with a test dashboard whose two panels select the same `devops_cli_` metric
- **THEN** the `web` HTTP fake received one request for that metric

### Requirement: The static lint sends no request

`devops grafana dashboards lint` SHALL send no request and print no request plan when `--live` is absent, with or without `--dry-run`.

#### Scenario: The lint without the live option sends no request

- **WHEN** `uv run pytest tests/grafana/test_dashboards_live_label.py -k no_request` runs the lint once without `--live` and once with `--dry-run` and without `--live`, against the `web` HTTP fake that records each request
- **THEN** the recorded request count is 0 after both runs and the output holds no planned request

### Requirement: The live lint under dry run prints the planned requests

`devops grafana dashboards lint` SHALL declare the option `--dry-run` and the dry-run class `request-plan`. With `--live` and a dry run, by the flag `--dry-run` or by `DEVOPS_CLI_DRY_RUN=true`, the command SHALL send no request, SHALL lint the local files, and SHALL print one planned `GET /api/v1/labels` request with `match[]` and `start` for each distinct `devops_cli_` metric of the dashboards.

#### Scenario: The flag form prints the plan

- **WHEN** `uv run pytest tests/grafana/test_dashboards_live_label.py -k dry_run_flag` runs `devops grafana dashboards lint --live --dry-run` on a test dashboard with two `devops_cli_` metrics, and once with `DEVOPS_CLI_DRY_RUN=true` and `--live`, with the `refuse_requests` fixture
- **THEN** each run exits 0, sends no request, and prints one planned `GET` of `/api/v1/labels` for each of the two metrics

### Requirement: The live lint stops when the Prometheus URL is not set

`devops grafana dashboards lint` SHALL exit 1 with the message `Prometheus URL not configured. Run: devops config set prometheus.url <url>` when `--live` is set, the run is not a dry run, and `prometheus.url` is not set, and SHALL send no request.

#### Scenario: A missing Prometheus URL stops the live lint

- **WHEN** `uv run pytest tests/grafana/test_dashboards_live_label.py -k url_is_not_set` runs the lint with `--live` and no `prometheus.url` in the settings
- **THEN** the command exits 1, prints `Prometheus URL not configured. Run: devops config set prometheus.url <url>`, and sends no request

### Requirement: The selector gives the positive label names

`SeriesSelector` SHALL hold the label names of its `=` and `=~` matchers in `positive_labels`, and SHALL leave out the label name of a `!=` or `!~` matcher and the `__name__` matcher.

#### Scenario: A selector with a negative matcher lists only its positive labels

- **WHEN** `uv run pytest tests/prometheus/test_promql_analysis.py -k positive_labels` runs with the case of the expression `devops_cli_service_jobs_total{job=~"$job",repo=~"$repo",result!="error"}`
- **THEN** the selector of that expression gives `job` and `repo` in `positive_labels` and does not give `result`

### Requirement: The Prometheus client reads the label names of one selector

`PrometheusClient.label_names(selector, *, start)` SHALL send one `GET /api/v1/labels` with `match[]` set to `selector` and `start` set to `start`, and SHALL return the label names of the response.

#### Scenario: The client sends the selector and the start time

- **WHEN** `uv run pytest tests/prometheus/test_prometheus_client.py -k label_names` runs against the `web` HTTP fake with `label_names("devops_cli_upstream_service_status", start="1700000000")`
- **THEN** the fake received one `GET /api/v1/labels` with `match[]` set to the selector and `start` set to `1700000000`, and the method returned the label names of the response

## MODIFIED Requirements

### Requirement: Dashboard rules documentation

The dashboard section of `k8s/README.md` SHALL name each lint rule, including the live label rule, and the ten unbounded labels.

#### Scenario: Rules in the k8s README

- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k dashboard_lint_rules` runs
- **THEN** the test passes and the dashboard section of `k8s/README.md` names each lint rule, including the live label rule, and the ten labels

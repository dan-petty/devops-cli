# grafana-dashboard-lint Specification

## Purpose
How `devops grafana dashboards lint` checks the queries of the panels of a Grafana dashboard before the dashboard reaches a server: which targets it reads, and which query it refuses.

## Requirements

### Requirement: The linter checks an expression target by its expression
For a target whose datasource type is `__expr__`, the linter SHALL read the query from `expression`, not from `expr`. It SHALL report an empty expression as `Panel target has an empty query`, and it SHALL NOT validate the expression as PromQL. A dashboard that the builders make SHALL have no `expression` key.

#### Scenario: A filled expression
- **WHEN** a panel has two Prometheus targets and a target of datasource type `__expr__` with the expression `$A + $B * 10`
- **THEN** the linter reports no error

#### Scenario: An empty expression
- **WHEN** a target of datasource type `__expr__` has an empty expression
- **THEN** the linter reports the error `Panel target has an empty query`

### Requirement: Lint and sync read the environment and the product dashboard folders by default
With no path, `devops grafana dashboards lint` SHALL lint the JSON files of `monitoring/dashboards` of the environment tree and of `k8s/devops/dashboards` in one run, so that a uid that two folders share is an error. It SHALL take one or more paths, and SHALL exit 1 and name a path that does not exist. With no `--dir`, `devops grafana dashboards sync` SHALL sync the JSON files of both folders. A tree with no `monitoring/dashboards` SHALL stop either command.

#### Scenario: Lint with no path
- **WHEN** `devops grafana dashboards lint --json --k8s-dir <tree>` runs in a checkout of devops-cli
- **THEN** the report names each JSON file of `monitoring/dashboards` of the tree and of `k8s/devops/dashboards`

#### Scenario: Sync with no folder
- **WHEN** `devops grafana dashboards sync --k8s-dir <tree>` runs against a Grafana double that accepts each save
- **THEN** it saves one dashboard for each JSON file of both folders, with the uid of the file

#### Scenario: A tree with no dashboard folder
- **WHEN** `devops grafana dashboards sync --dry-run` runs on a tree with no `monitoring/dashboards`
- **THEN** it exits non-zero and names the folder and `--k8s-dir`

### Requirement: A target with no refId gets the id that Grafana gives it
The linter SHALL give each target that states no refId the id that Grafana gives it when it loads the panel: the first id in the order A to Z, then AA, AB and so on, that no target of the panel holds. The linter SHALL report a duplicate refId only when two targets of a panel hold the same id after that step.

#### Scenario: Two targets with no refId are no duplicates
- **WHEN** The linter reads a panel with two targets that state no refId.
- **THEN** It reports no "Duplicate target refId" error, because the targets get the ids A and B.

#### Scenario: A stated id is skipped
- **WHEN** The linter reads a panel whose first target states no refId and whose second target states `A`.
- **THEN** The first target gets the id B, and the linter reports no duplicate.

#### Scenario: Two stated ids stay duplicates
- **WHEN** The linter reads a panel with two targets that state `A` and a third that states none.
- **THEN** It reports one error "Duplicate target refId 'A'; a series will be dropped".

### Requirement: Range variable rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target uses `$__range` and is not instant, except in a range window that `@ end()` or `@ start()` pins to one end of the query range.

#### Scenario: Range variable in a graph target
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k range_variable` runs on a fixture dashboard whose `timeseries` Prometheus target uses `$__range` and is not instant
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target with `$__rate_interval` gives no issue

#### Scenario: A window pinned to the end of the range
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k pinned_to_its_end` runs on a fixture time series whose target ranks its entities with `sum_over_time((x)[$__range:$__interval] @ end())`
- **THEN** the report holds no range variable error

### Requirement: Range variable off a graph panel
The linter MUST NOT report a range variable error for a `stat`, `table`, `gauge` or `heatmap` panel.

#### Scenario: Range variable in a stat panel
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k range_variable_stat` runs on a fixture dashboard whose `stat` Prometheus target uses `$__range`
- **THEN** the test passes and the report holds no issue for that panel

### Requirement: Fixed window rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target has a rate, irate, increase or delta window that is not `[$__rate_interval]` or `[$__interval]`.

#### Scenario: Fixed rate window
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k fixed_window` runs on a fixture target that uses `rate(http_requests_total[5m])`
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target with `[$__rate_interval]` gives no issue

### Requirement: Constant zero fallback rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target contains `or vector(0)`.

#### Scenario: Constant zero fallback
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k vector_zero` runs on a fixture target that ends with `or vector(0)`
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target without the fallback gives no issue

### Requirement: Unbounded label rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target groups by, or shows in its legend, one of the ten labels of `CONST_GRAFANA_UNBOUNDED_LABELS` and holds no positive matcher for that label.

#### Scenario: Unbounded pod label
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k unbounded_label` runs on a fixture target that groups by `pod` and holds no `pod` matcher
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target with `pod=~"$pod"` gives no issue, and a label outside the ten gives no issue

### Requirement: Histogram count on a seconds axis
The linter SHALL report an error when a Prometheus target expression contains `histogram_count`, the panel unit is `s` or `ms`, and no field override names the target refId.

#### Scenario: Histogram count on a seconds panel
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k histogram_count_unit` runs on a fixture panel with unit `s` and a target that contains `histogram_count`
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and a field override for that refId with unit `short` gives no issue

### Requirement: Panels in collapsed rows
The linter SHALL check each panel inside a collapsed row and count it in `panel_count`.

#### Scenario: Defect in a collapsed row
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k collapsed_row` runs on a fixture dashboard whose collapsed row holds a panel with a lint defect
- **THEN** the test passes and the report names the defect with the dashboard, the panel and the refId, and `panel_count` includes the nested panel

### Requirement: Product dashboards lint clean
Each dashboard JSON file under `k8s/devops/dashboards/` MUST lint clean with no per-file and no per-rule exemption.

#### Scenario: Product dashboard lint test
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k test_repository_dashboards_lint_clean` runs over each dashboard JSON file under `k8s/devops/dashboards/`
- **THEN** the test passes for every file, and no fixed rate or increase window remains

### Requirement: Dashboard test runtime
The new rules SHALL add less than 2 s to the dashboard test run.

#### Scenario: Dashboard lint runtime
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py --durations=0` runs
- **THEN** the lint test of the product dashboards reports a duration under 2 s

### Requirement: Dashboard rules documentation

The dashboard section of `k8s/README.md` SHALL name each lint rule, including the live label rule, and the ten unbounded labels.

#### Scenario: Rules in the k8s README

- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k dashboard_lint_rules` runs
- **THEN** the test passes and the dashboard section of `k8s/README.md` names each lint rule, including the live label rule, and the ten labels

### Requirement: The linter checks GitHub data source targets and Workflow_Runs bounds
For a target whose datasource type is `grafana-github-datasource`, the linter SHALL require a non-empty `queryType`, SHALL NOT report `"Panel target has an empty query"`, SHALL NOT validate `expr` as PromQL, and for `queryType == "Workflow_Runs"` SHALL require a panel `timeFrom` of 7 days or less.

#### Scenario: Valid GitHub target, missing queryType, and unbounded Workflow_Runs
- **WHEN** `devops grafana dashboards lint` inspects a `grafana-github-datasource` target with `Releases`, a target with empty `queryType`, and a `Workflow_Runs` target whose panel has no `timeFrom`
- **THEN** the `Releases` target produces no error, the empty `queryType` target reports an error naming the panel and missing query type, and the unbounded `Workflow_Runs` target reports an error naming the panel and bound

### Requirement: Sentence-case panel title rule
For non-upstream dashboards, the dashboard linter SHALL report a warning when any visualisation or row panel title uses Title Case, while permitting capitals on the first word, acronyms, unit symbols, and proper names.

#### Scenario: Title Case panel and row titles warn
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a visualisation or row panel titled `CPU Usage`
- **THEN** it returns a warning naming `CPU Usage`

#### Scenario: Allowed capitals pass
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a panel titled `Requests to GitHub API in MB`
- **THEN** it returns no title warning for that panel

### Requirement: Visualisation panel description rule
For non-upstream dashboards, the dashboard linter SHALL report a warning when a visualisation panel has no description, and SHALL exempt row panels and upstream copies.

#### Scenario: Visualisation panel without description warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a visualisation panel titled `CPU usage` with no description
- **THEN** it returns a warning naming `CPU usage`

#### Scenario: Row panels and upstream copies are exempt
- **WHEN** `lint_dashboard` runs on a row panel with no description or an upstream copy with a Title Case panel and no description
- **THEN** it returns no title or description warning for those panels

### Requirement: Folder structure rule
For non-upstream dashboards, the dashboard linter SHALL report a warning for each of these: a `refresh` faster than 1 minute, a `timezone` other than `utc`, an empty `description`, no `tags`, no link of the type `dashboards` that has `tags`, and a link of the type `link` whose `url` starts with `/d/`. It SHALL report nothing for an upstream copy.

#### Scenario: A dashboard with the structure has no finding
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard with a description, tags, the timezone `utc`, the refresh `1m` and one `dashboards` link with tags
- **THEN** it returns no dashboard-level warning

#### Scenario: A dashboard that breaks the structure warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard with the refresh `10s`, the timezone `browser`, no description, no tags and no link
- **THEN** it returns one warning for each of the five parts

#### Scenario: A link to one dashboard warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard that has a link of the type `link` with the url `/d/pipeline`
- **THEN** it returns a warning that names the title of the link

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

### Requirement: Panel unit ids follow CONST_GRAFANA_UNIT_IDS
On non-upstream dashboards, `devops grafana dashboards lint` SHALL reject any non-empty default or override `unit` outside `CONST_GRAFANA_UNIT_IDS` across all panel types.

#### Scenario: Disallowed default or override unit fails lint
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k unit_id_rule` lints a `barchart` with default unit `percent` and a `timeseries` with override unit `ms`
- **THEN** each produces one unit error naming the panel and unit, while `percentunit` passes and upstream dashboards are skipped

### Requirement: Value axis titles end with a unit in parentheses
On non-upstream dashboards, `devops grafana dashboards lint` SHALL reject any `timeseries` or `barchart` panel whose `axisPlacement` is not `hidden` when `fieldConfig.defaults.custom.axisLabel` is empty or does not end with a unit in parentheses.

#### Scenario: Missing or unitless axis title fails lint
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k axis_title_rule` lints panels with missing, plain, parenthesized, and hidden value axes
- **THEN** missing and plain axis titles fail, parenthesized and hidden value axes pass, and upstream dashboards are skipped

### Requirement: The panel schema reads the noValue text

The panel schema of `src/devops_cli/grafana/schema.py` SHALL read `fieldConfig.defaults.noValue` as the optional string field `no_value`, so that the lint reads the text that a panel shows when its query returns no series.

#### Scenario: A dashboard panel holds a noValue text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k no_value_field` loads a dashboard whose stat panel holds `"fieldConfig": {"defaults": {"noValue": "0"}}`
- **THEN** the `field_config.defaults.no_value` of the panel is `"0"`, and a panel without the key gives `None`

### Requirement: The lint reports a stat or bar counter panel with no noValue

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL warn when a `stat`, `barchart` or `bargauge` panel applies `increase()` or `rate()` to a `_total` metric and its `noValue` is unset or empty, naming the panel and `noValue`. The broad rule also warns, giving two warnings. A panel with a `noValue` SHALL give no warning.

#### Scenario: A counter stat panel without a noValue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_without_no_value` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/counter_without_no_value/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold two warnings whose `panel` is `Commands in the range`: the warning of the counter rule, whose `message` holds `counts a counter with no noValue`, and the warning of the broad rule, whose `message` holds `has a query target and no noValue`

#### Scenario: A counter stat panel with a noValue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_with_no_value` lints the payload of that fixture with `"noValue": "0"` added to the defaults of its panel
- **THEN** the report holds no warning

### Requirement: The lint reports a table counter panel without the no-events text

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL warn when a `table` panel applies `increase()` or `rate()` to a `_total` metric and its `noValue` is not `No events in range`, naming the panel and `No events in range`. When `noValue` is unset or empty, the broad rule also warns, giving two warnings.

#### Scenario: A counter table panel without the no-events text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_table_without_no_value` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/counter_table_without_no_value/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold two warnings whose `panel` is `Commands in the range`: the warning of the table rule, whose `message` holds `No events in range`, and the warning of the broad rule, whose `message` holds `has a query target and no noValue`

### Requirement: The lint reports a blocked panel that does not name its issue

`src/devops_cli/grafana/linter.py` SHALL hold the table `_BLOCKED_PANEL_ISSUES` that maps the six `devops_cli:job_*` recording rules to `dan-petty/homelab#293`. For a dashboard that is not an upstream copy, the lint SHALL warn when a target selects a metric of that table and the panel description lacks the issue text. The warning SHALL name the panel and the issue.

#### Scenario: The table names the issue of each blocked metric

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_issues` reads `_BLOCKED_PANEL_ISSUES`
- **THEN** it holds 6 entries, each `dan-petty/homelab#293`, for the six `devops_cli:job_*` recording rules

#### Scenario: A blocked panel without its issue in the description

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_without_issue` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/blocked_panel_without_issue/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold one warning whose `panel` is `Job grade of the example` and whose `message` holds `dan-petty/homelab#293`

#### Scenario: A blocked panel that names its issue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_with_issue` lints the payload of that fixture with `dan-petty/homelab#293` added to the description of the panel
- **THEN** the lint gives no warning

### Requirement: Each counter panel states its empty case

Each panel with a query target in the seven dashboards SHALL set a non-empty `noValue`: the 48 panels of #9527 keep their count (`0`), share, or `No events in range` text, and each other panel with a target SHALL set `No data in the selected range.` Panels blocked by `dan-petty/homelab#293` SHALL name that issue in their description and state their empty case.

#### Scenario: The counter panels of the seven dashboards

- **WHEN** `grep -c '"noValue"' k8s/devops/dashboards/*.json` runs
- **THEN** the counts are `ai-spend.json` 19, `devops-ai-rag.json` 12, `devops-cli.json` 17, `project-brain.json` 21, `project-metrics.json` 18, `roadmap-pipeline.json` 25 and `roadmap-service-telemetry.json` 50, one for each panel with a query target

### Requirement: The seven dashboards pass every empty-case rule

The seven dashboards under `k8s/devops/dashboards/` SHALL pass `devops grafana dashboards lint` with zero errors and zero warnings.

#### Scenario: Lint the product dashboards

- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** the command exits 0 and prints `Linted 7 dashboard(s), 196 panel(s): 0 error(s), 0 warning(s).`

### Requirement: A panel with a target and no text is reported

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL report a warning for each panel that has one or more query targets and whose `fieldConfig.defaults.noValue` is unset or empty. The warning SHALL name the panel and `noValue`. A panel with no query target SHALL give no warning.

#### Scenario: A panel with a target and no text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k no_value` runs `test_a_panel_with_a_target_and_no_no_value_is_reported` on a complete dashboard whose one panel has a target and no `fieldConfig.defaults.noValue`
- **THEN** the test passes and the report holds one warning that names the panel and `noValue`

#### Scenario: A panel with no target

- **WHEN** `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k no_value` runs `test_a_row_and_a_text_panel_with_no_target_get_no_no_value_warning` on a row panel and a text panel that hold no target
- **THEN** the test passes and the report holds no `noValue` warning for either panel

### Requirement: A panel with a target and a text is accepted

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL report no finding for a panel that has one or more query targets and a non-empty `fieldConfig.defaults.noValue`.

#### Scenario: A panel with a target and a text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k no_value` runs `test_a_panel_with_a_target_and_a_no_value_is_accepted` on a complete dashboard whose one panel has a target and the text `No data in the selected range.`
- **THEN** the test passes and the report holds no finding for the panel

### Requirement: The seven dashboards state the empty case of every panel with a target

Each panel with a query target in the seven dashboards of `k8s/devops/dashboards/` SHALL set a non-empty `fieldConfig.defaults.noValue`.

#### Scenario: The product dashboards pass the rule

- **WHEN** `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k product_dashboards` runs the test that holds every warning of the seven dashboards
- **THEN** the test passes and the lint reports no panel with a missing or empty `noValue`

### Requirement: A count series on a seconds axis
The linter SHALL report a Prometheus target that reads a `_count` series without the `_sum` of the
same metric as it reports `histogram_count`. A `_count` beside its `_sum` is the divisor of a mean,
and SHALL NOT be reported.

#### Scenario: A mean latency
- **WHEN** a panel with unit `s` divides the rate of `x_seconds_sum` by the rate of `x_seconds_count`
- **THEN** the lint of the dashboard reports no error

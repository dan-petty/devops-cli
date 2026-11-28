## ADDED Requirements

### Requirement: Range variable rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target uses `$__range` and is not instant.

#### Scenario: Range variable in a graph target
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k range_variable` runs on a fixture dashboard whose `timeseries` Prometheus target uses `$__range` and is not instant
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target with `$__rate_interval` gives no issue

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
The dashboard section of `k8s/README.md` SHALL name each of the five rules and the ten unbounded labels.

#### Scenario: Rules in the k8s README
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k rules_documented` runs
- **THEN** the test passes and the dashboard section of `k8s/README.md` names the five rules and the ten labels

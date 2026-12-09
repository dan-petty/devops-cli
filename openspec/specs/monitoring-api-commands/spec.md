# monitoring-api-commands Specification

## Purpose

Aligns `devops grafana` and `devops prometheus` API subcommands with their HTTP route nouns and verbs (`alert-rules list`, `dashboards get`, `dashboards update`, `datasources list`, `rules list`, `targets list`), removes legacy leaf paths, and updates references and command docs.

## Requirements

### Requirement: Grafana and Prometheus API commands match route nouns and verbs

`devops grafana alert-rules list`, `devops grafana dashboards get <uid>`, `devops grafana dashboards update <file>`, `devops grafana datasources list`, `devops prometheus rules list`, and `devops prometheus targets list` SHALL map to their Grafana and Prometheus REST endpoints (`GET /api/v1/provisioning/alert-rules`, `GET /api/dashboards/uid/{uid}`, `POST /api/dashboards/db`, `GET /api/datasources`, `GET /api/v1/rules`, `GET /api/v1/targets`) and send zero requests under `--dry-run`.

#### Scenario: Dry-run and API route name checks pass

- **WHEN** tests run `devops grafana alert-rules list --dry-run`, `devops grafana dashboards get demo --dry-run`, `devops grafana dashboards update`, `devops grafana datasources list --dry-run`, `devops prometheus rules list --dry-run`, and `devops prometheus targets list --dry-run`
- **THEN** all six commands succeed under their route-derived names with expected HTTP methods, paths, and zero network calls

### Requirement: Legacy Grafana command aliases are removed while retained commands work

`devops grafana alerts` *(example)*, `devops grafana dashboards export` *(example)*, and `devops grafana dashboards import` *(example)* SHALL exit 2 when invoked, while retained paths `devops grafana dashboards list`, `devops grafana dashboards sync`, `devops grafana dashboards lint`, `devops grafana search`, `devops prometheus query`, `devops prometheus query-range`, and `devops prometheus analyze` SHALL continue answering `--help`.

#### Scenario: Removed paths exit 2 and retained paths exit 0

- **WHEN** tests invoke `--help` on the three removed Grafana paths and the seven retained monitoring paths
- **THEN** the removed paths exit 2 and the retained paths exit 0

### Requirement: Prometheus range commands parse relative, Unix, and RFC 3339 time options
`devops prometheus query-range` (`--start`, `--end`) and `devops prometheus analyze` (`--start`) SHALL use `parse_time_option` to convert relative durations, keep non-negative Unix timestamps, convert offset-aware RFC 3339 timestamps, default omitted `--end` to current Unix seconds, emit identical timestamps in `--dry-run`, exit 2 before HTTP calls on invalid values, and document all three forms in help and generated docs.

#### Scenario: Time options parse consistently across live requests and dry runs
- **WHEN** `devops prometheus query-range` and `analyze` receive relative durations (`2h`, `1h`), plain Unix timestamps (`1764806400`), offset-aware RFC 3339 strings, omitted `--end`, or invalid values
- **THEN** valid options resolve to matching Unix timestamps in both live HTTP requests and `--dry-run`, invalid options exit 2 before any request, `parse_duration` stays unchanged, and `devops docs check` passes

### Requirement: Dashboards get prints on stdout by default
`devops grafana dashboards get <uid>` SHALL print the dashboard JSON on stdout and write no file when `--output` is absent or is `-`, and SHALL write the file and print the `Exported` line when `--output` names a path in the current folder.

#### Scenario: No output option
- **WHEN** `uv run pytest tests/commands/test_grafana.py` runs `devops grafana dashboards get cluster-overview` in an empty folder against a fake Grafana
- **THEN** the command exits 0, stdout parses as JSON equal to the served document, and the folder holds no new file

#### Scenario: A dash
- **WHEN** the same command runs with `--output -`
- **THEN** the result is the same and no file named `-` exists

#### Scenario: A path
- **WHEN** the command runs with `--output exported.json`
- **THEN** the file holds the JSON

### Requirement: Prometheus query outputs preserve the metric name and support serialization formats
`devops prometheus query` and `devops prometheus query-range` SHALL render series using `PrometheusSeries.series_str` (`<metric>{k="v"}`, `<metric>`, `{k="v"}`, or `{}`) in text/table output (with column `Series` in `query`), keep `label_str` unchanged for LogQL callers, and accept `--format` (`table`, `json`, `yaml`) and `--json` emitting `query`, `status`, and `series` with full `labels` including `__name__`.

#### Scenario: Instant and range queries show metric names and serialize to JSON
- **WHEN** `tests/models/test_prometheus_models.py` and `tests/commands/test_prometheus.py` invoke `series_str`, `devops prometheus query`, and `devops prometheus query-range` with `--format table` or `--format json` / `--json`
- **THEN** table/range text displays `__name__` instead of `(no labels)` and JSON output includes `series[0].labels.__name__` alongside values

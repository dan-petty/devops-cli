## ADDED Requirements

### Requirement: Sloth renders the SLO rule groups
`devops_cli.prometheus.slo_render` SHALL invoke `sloth generate --default-slo-period 28d` over `k8s/devops/monitoring/slos/` via `run_subprocess` and splice the 12 `sloth-slo-*` groups into `k8s/devops/monitoring/prometheus-rules-values.yaml`. The manual pre-commit hook `sloth-render` SHALL fail on drift.

#### Scenario: Rendered rules match committed values
- **WHEN** `uv run pre-commit run sloth-render --hook-stage manual --all-files` runs
- **THEN** the hook exits 0 and `k8s/devops/monitoring/prometheus-rules-values.yaml` holds the 12 `sloth-slo-*` groups rendered by `sloth generate`

#### Scenario: Missing sloth binary reports devtools image
- **WHEN** `resolve_sloth_binary` runs without `sloth` on `PATH`
- **THEN** it raises `ConfigurationError` naming `sloth` and `ghcr.io/dan-petty/devtools`

## MODIFIED Requirements

### Requirement: The product alert rules have their own values file
The product rule file `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold, under `serverFiles.devops_cli_alerting_rules.yml`, each rule group that selects a `devops_cli_` series and the 12 `sloth-slo-*` groups rendered from the four SLO specs.

#### Scenario: The product file holds the groups that watch a devops_cli series
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and the product file holds each group that selects a `devops_cli_` series and the 12 `sloth-slo-*` groups

### Requirement: The monitoring tests count each recorded series as served
`SERVED_SERIES` SHALL hold each `record` name of every group of the product rule file, including the 12 `sloth-slo-*` groups, and each metric that their rules select.

#### Scenario: A recorded series that nothing serves fails
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and a record name or a selected metric outside `SERVED_SERIES` fails the check

### Requirement: One promtool case file for each SLO
`promtool check rules` and `promtool test rules` MUST pass on the four Sloth SLO rule sets, with one case file for each SLO, and each case MUST end within the rounds bound of the monitoring tests.

#### Scenario: Each SLO has a case file
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, `promtool check rules` and `promtool test rules` exit 0, and each alert of the four Sloth SLO sets has a case

#### Scenario: A case of days keeps its short window
- **WHEN** the command runs the case of a 1-day or a 3-day long window
- **THEN** the command exits 0, the file evaluates its rules each 5 minutes, each case samples each minute, the 5-minute short window holds five samples, and the case ends within the rounds bound

### Requirement: A runbook row for each SLO alert
The Alerting table of `k8s/README.md` SHALL give a row for each alert of the four Sloth SLO alert groups, and each row SHALL render every cell of the header.

#### Scenario: Each SLO alert has a row
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0, and each alert name of the four `sloth-slo-alerts-*` groups has a row that renders every column of the `Alert | Fires when | For | Severity | Do this` header

### Requirement: Duplicate Job series collapse before the duration join and total count
The `runner-jobs-duration` spec SHALL collapse duplicate time series per `job_name` with `max by (job_name)` on each side of the `error_query` subtraction and on the completion metric inside `total_query`.

#### Scenario: Duplicate Job series do not fail the ratio or inflate the count
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs with two `kube_job_status_start_time` and two `kube_job_status_completion_time` series for the same `job_name`
- **THEN** the command exits 0 and the recorded error ratio equals the ratio over distinct Jobs

## REMOVED Requirements

### Requirement: Each burn-rate alert needs 20 events in its long window
**Reason**: Sloth v0.16.0 renders standard multi-window multi-burn-rate alerts directly without a custom 20-event guard (#7504).
**Migration**: Use native Sloth `sloth-slo-alerts-*` rules (`LlmGatewayLatency`, `LlmGatewayRequests`, `RoadmapServiceRounds`, `RunnerJobsDuration`).

### Requirement: Event guard matches outer aggregation grouping labels
**Reason**: The custom Python `_event_guard` generator in `slo_rules.py` is deleted in favor of `sloth generate` (#7504).
**Migration**: Render SLO rules with `devops_cli.prometheus.slo_render` (`pre-commit run sloth-render --hook-stage manual`).

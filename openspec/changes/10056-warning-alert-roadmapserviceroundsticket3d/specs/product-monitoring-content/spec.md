# Spec Delta

## ADDED Requirements

### Requirement: Each Sloth SLO alert carries its severity
Each Sloth spec under `k8s/devops/monitoring/slos/` SHALL set `severity: critical` in `alerting.page_alert.labels` and `severity: warning` in `alerting.ticket_alert.labels`, so that each alert of the four `sloth-slo-alerts-*` groups carries `severity` beside `sloth_severity`. The page alert SHALL carry `critical` and the ticket alert SHALL carry `warning`, which is the `severity` that the hand-rendered SLO rules set before #10066.

#### Scenario: The rendered SLO alerts carry a severity
- **WHEN** `uv run pre-commit run sloth-render --hook-stage manual --all-files` runs
- **THEN** the hook exits 0, and each of the 8 alerts of the four `sloth-slo-alerts-*` groups of `k8s/devops/monitoring/prometheus-rules-values.yaml` carries `severity: critical` with `sloth_severity: page` or `severity: warning` with `sloth_severity: ticket`

#### Scenario: The manifest checks accept the rendered rules
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the command exits 0 and the product values file renders

#### Scenario: The promtool cases hold the severity of each alert
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool` runs
- **THEN** the command exits 0, `promtool check rules` accepts the product values file, and the four SLO case files pass with the `severity` label of each alert

### Requirement: The rounds SLO alert summary names the repository and the row
The `roadmap-service-rounds` Sloth spec SHALL set the `summary` annotation of its page alert and of its ticket alert to a text that names `{{$labels.repo}}` and `{{$labels.row}}`. The three other Sloth specs SHALL keep the Sloth summary, because their alerts carry no `repo` and no `row`.

#### Scenario: The rounds SLO summary names the repository and the row
- **WHEN** `uv run pre-commit run sloth-render --hook-stage manual --all-files` runs
- **THEN** the hook exits 0, and the `summary` of each of the 2 `RoadmapServiceRounds` alerts holds `{{$labels.repo}}` and `{{$labels.row}}`

#### Scenario: The promtool case of the rounds SLO reads the summary
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py -k "promtool or slo_roadmap_service_rounds"` runs
- **THEN** the command exits 0 and each alert of the case file holds the summary of its alert

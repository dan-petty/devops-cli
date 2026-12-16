## ADDED Requirements

### Requirement: A Sloth page alert files an incident only with enough events
The incident step SHALL file an incident for an unsilenced `sloth_severity="page"` alert only when it fired for `burn_rate_hours` or more and its series holds `min_events` events or more in the 28-day window. It SHALL count them with the total query of the spec in `--slo-dir`, sent to `prometheus.url`, for the labels that the query groups by. Another `sloth_severity` SHALL file nothing.

#### Scenario: A page alert with enough events files one incident
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k enough_events` runs the step while a page alert fires for 90 minutes and its series holds 20 events
- **THEN** one issue opens with the title `fix(monitoring): incident on SLO roadmap-service/rounds, trigger 1`

#### Scenario: A single failed event files nothing
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k single_failed_event` runs the step while the series of the alert holds 1 event and another series of the SLO holds 500
- **THEN** no issue opens

#### Scenario: A young page alert and a ticket alert read no events
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k no_trigger` runs the step with a page alert of 30 minutes, and with a ticket alert
- **THEN** the step sends no Prometheus query and opens no issue

### Requirement: The incident step fails when it cannot count the events
When `prometheus.url` is not set, the Prometheus read fails, or `--slo-dir` holds no spec with the `sloth_id` of a page alert, the step SHALL file no incident for that alert, SHALL file the incidents of the signals that it could judge, and SHALL then exit 1 with one error line.

#### Scenario: Prometheus refuses the read, or no spec matches
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k cannot_count` runs the step while such a page alert and a critical alert fire
- **THEN** the issue of the critical alert opens and the step exits 1

#### Scenario: No Prometheus URL
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k without_a_prometheus_url` runs the step with no `prometheus.url`
- **THEN** the step exits 1 and the error names `prometheus.url`

#### Scenario: Dry run
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k events_read` runs the step with `--dry-run` while `prometheus.url` is set
- **THEN** the output names the Prometheus read, and the step sends no request

## MODIFIED Requirements

### Requirement: Cluster manifest enables incident polling and egress
`roadmap.incident.alertmanager_url` of `k8s/devops/configmap.yaml` SHALL name Alertmanager on TCP `9093`, with mode `"on"`. CronJob `roadmap-incident` SHALL set `DEVOPS_CLI_PROMETHEUS_URL` and mount the Sloth specs for `--slo-dir`. `roadmap-incident-egress` SHALL admit its pods to namespace `monitoring` on TCP `9093` and `9090` only, and the Service policy SHALL admit no TCP `9093`.

#### Scenario: Cluster configuration validation
- **WHEN** `devops k8s lint k8s/devops` runs, and `kubectl apply --dry-run=server` runs on the CronJob, the ConfigMap and the NetworkPolicy that `kustomize build k8s/devops` renders
- **THEN** each passes, and the API server accepts each object

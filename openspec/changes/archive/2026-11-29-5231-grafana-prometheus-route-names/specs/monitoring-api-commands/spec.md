# Specification: `monitoring-api-commands`

## Purpose

Aligns `devops grafana` and `devops prometheus` API subcommands with their HTTP route nouns and verbs (`alert-rules list`, `dashboards get`, `dashboards update`, `datasources list`, `rules list`, `targets list`), removes legacy leaf paths, and updates references and command docs.

## ADDED Requirements

### Requirement: Grafana and Prometheus API commands match route nouns and verbs

`devops grafana alert-rules list`, `devops grafana dashboards get <uid>`, `devops grafana dashboards update <file>`, `devops grafana datasources list`, `devops prometheus rules list`, and `devops prometheus targets list` SHALL map to their Grafana and Prometheus REST endpoints (`GET /api/v1/provisioning/alert-rules`, `GET /api/dashboards/uid/{uid}`, `POST /api/dashboards/db`, `GET /api/datasources`, `GET /api/v1/rules`, `GET /api/v1/targets`) and send zero requests under `--dry-run`.

#### Scenario: Dry-run and API route name checks pass

- **WHEN** tests run `devops grafana alert-rules list --dry-run`, `devops grafana dashboards get demo --dry-run`, `devops grafana dashboards update`, `devops grafana datasources list --dry-run`, `devops prometheus rules list --dry-run`, and `devops prometheus targets list --dry-run`
- **THEN** all six commands succeed under their route-derived names with expected HTTP methods, paths, and zero network calls

### Requirement: Legacy Grafana command aliases are removed while retained commands work

`devops grafana alerts`, `devops grafana dashboards export`, and `devops grafana dashboards import` SHALL exit 2 when invoked, while retained paths `devops grafana dashboards list`, `devops grafana dashboards sync`, `devops grafana dashboards lint`, `devops grafana search`, `devops prometheus query`, `devops prometheus query-range`, and `devops prometheus analyze` SHALL continue answering `--help`.

#### Scenario: Removed paths exit 2 and retained paths exit 0

- **WHEN** tests invoke `--help` on the three removed Grafana paths and the seven retained monitoring paths
- **THEN** the removed paths exit 2 and the retained paths exit 0

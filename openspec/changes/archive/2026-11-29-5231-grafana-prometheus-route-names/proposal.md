# Proposal: #5231

## Why
Single-route Grafana and Prometheus CLI commands do not follow ADR 0037 resource-noun and verb naming. Users must guess bare nouns such as `grafana alerts` and custom verbs such as `dashboards export` and `dashboards import` instead of uniform `<group> <resource> <verb>` names.

## What Changes
- Move `devops grafana alerts` to `devops grafana alert-rules list`.
- Move `devops grafana dashboards export` to `devops grafana dashboards get`.
- Move `devops grafana dashboards import` to `devops grafana dashboards update`.
- Move `devops grafana datasources` to `devops grafana datasources list`.
- Move `devops prometheus rules` to `devops prometheus rules list`.
- Move `devops prometheus targets` to `devops prometheus targets list`.
- Keep retained paths (`grafana dashboards list`, `grafana dashboards sync`, `grafana dashboards lint`, `grafana search`, `prometheus query`, `prometheus query-range`, `prometheus analyze`) and `CONST_MCP_EXPOSURE_TABLE` rows (`grafana dashboards list`, `prometheus query`) unchanged.
- Update dry-run tests, API command name tests, command references across docs and knowledge base files, and generated command reference docs.

## Capabilities

### New Capabilities
- `monitoring-api-commands`: Align Grafana and Prometheus HTTP API command names with their REST route nouns and verbs under ADR 0037.

### Modified Capabilities
- None.

## Impact
- `src/devops_cli/commands/grafana.py` and `src/devops_cli/commands/prometheus.py`: subgroup structure and command names change without aliasing old leaf paths.
- `src/devops_cli/lang/en/help.py`: group and command help entries updated.
- `src/devops_cli/roadmap/project_review/readiness.py`, `k8s/README.md`, `docs/guidelines/production-readiness.md`, and `src/devops_cli/ai/knowledge_base/it_domains/tools/{grafana,prometheus}.md`: command strings updated.
- `docs/CLI_REFERENCE.md`, `docs/commands/grafana.md`, and `docs/commands/prometheus.md`: regenerated via `devops docs generate`.

## Feasibility
Verified against `src/devops_cli/commands/grafana.py`, `src/devops_cli/commands/prometheus.py`, `src/devops_cli/grafana/grafana_plans.py`, `src/devops_cli/prometheus/prometheus_plans.py`, and `tests/commands/test_api_command_names.py`. All five single-route list/get endpoints (`GET /api/v1/provisioning/alert-rules`, `GET /api/dashboards/uid/{uid}`, `GET /api/datasources`, `GET /api/v1/rules`, `GET /api/v1/targets`) map deterministically to the ADR 0037 route names via `check_api_command_name`, while `POST /api/dashboards/db` stays verified in `tests/commands/test_grafana.py` as `grafana dashboards update`.

## Existing Tool Considered
Reuses the existing Typer subgroup structure (`new_typer`) and the shared ADR 0037 verifier `check_api_command_name` in `tests/commands/test_api_command_names.py` (#5230).

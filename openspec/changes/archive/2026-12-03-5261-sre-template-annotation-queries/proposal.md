# Proposal

## Why

DESIGN.md C8 asks for deploys and incidents as vertical lines on a chart, and no service dashboard draws them (#5261). A reader who sees a signal change cannot tell from the dashboard if a sync of Argo CD or a critical alert came at the same time. Prometheus already holds both facts, so two annotation queries give the lines with no credential, no service and no NetworkPolicy change.

## What Changes

- `service_dashboard` writes two Prometheus annotation queries in place of the empty list: "Deploys" (`sum by (name) (increase(argocd_app_sync_total{phase="Succeeded", name=~"devops|llm"}[2m])) > 0`, step `60s`, title `{{name}} sync`) and "Incidents" (`ALERTS{alertstate="firing", severity="critical"}`, title `{{alertname}}`). The builder `AnnotationQuery` of the Grafana Foundation SDK writes them, and the line color is the Grafana color name `text`. The early return for a spec with variables stays, so a generic dashboard has the same two queries.
- `k8s/devops/dashboards/devops-cli.json` (uid `devops-cli-telemetry`) gets the same two queries.
- The Grafana row of `docs/DESIGN.md` records the known gap: Grafana shows the annotation text only on hover, so the lines do not meet the label above the plot of C8, or C11.
- The change carries a spec delta because the template builds the dashboard that Grafana serves, and a consumer observes the annotation queries.
- Grafana adds its own built-in annotation query to a dashboard whose list has none, so the change writes no built-in entry.
- The dashboards copied from upstream stay as published.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `service-dashboard-template`: A dashboard has a deploy and an incident annotation query.

## Impact

- Code: `src/devops_cli/grafana/service_dashboard.py`
- Manifests: `k8s/devops/dashboards/devops-cli.json`
- Documents: `docs/DESIGN.md`
- Tests: `tests/grafana/test_service_dashboard.py`
- Cost: one or two more queries at each dashboard load. A self-heal sync also counts as a sync. No data leaves the cluster.
- Unblocks dan-petty/homelab#296, which rebuilds the service dashboards with the new release.

## Feasibility

- Command output from the live Prometheus (`devops prometheus query`), 2026-12-03: `sum by (name) (increase(argocd_app_sync_total{phase="Succeeded", name=~"devops|llm"}[24h]))` returns 2 series (`name=devops` 4.0 and `name=llm` 1.0), so the deploy metric and its labels exist.
- Command output, same day: `count by (alertname) (max_over_time(ALERTS{alertstate="firing", severity="critical"}[7d]))` returns 8 series, so the incident query returns one series for each critical alert that fired.
- Library source: `grafana_foundation_sdk.builders.dashboard.AnnotationQuery` has `name`, `datasource`, `enable`, `icon_color`, `expr`, `step` and `title_format`, so the JSON dict is not needed. The built dashboard of a fixture spec has `annotations` equal to `{}`, so the template sets the list itself.
- `k8s/devops/dashboards/devops-cli.json` has `"annotations": {"list": []}` before the change.
- First check against the real system: `uv run devops ci test tests/grafana/test_service_dashboard.py` fails on the base with an empty annotation list.

## Existing Tool Considered

Grafana OSS (grafana/grafana, AGPL-3.0, deployed) covers the need with its annotation queries on the Prometheus data source, and the Grafana Foundation SDK of the template has the builder. No new code builds a tool: the change adds one tuple of two entries and one function of about 10 lines. The Argo CD Notifications Grafana service is rejected in the design. The change deletes no internal code.

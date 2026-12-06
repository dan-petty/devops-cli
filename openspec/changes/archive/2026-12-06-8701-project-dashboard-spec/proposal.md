# Proposal: #8701

## Why
`openspec/specs/project-metrics-dashboard/spec.md` names panel titles (`Commits per Release`, `Active Items by State`, `Oldest Item Age by State`), gauge queries with `[$__range]`, a `label_replace` release query, and a claim-age query that do not match `k8s/devops/dashboards/project-metrics.json` on `main`. Because no check compares the spec against the dashboard JSON, spec-dashboard drift went unnoticed.

## What Changes
- Update `openspec/specs/project-metrics-dashboard/spec.md` via OpenSpec delta archive so its panel titles (`Commits & Pull Requests per Release`, `Items by Release`, `Items by state`, `Oldest Item Age by Phase`, `Inbox Items by Kind`) and PromQL queries (`[1h]` window with `job`/`repo`/`release` filters) match `k8s/devops/dashboards/project-metrics.json`.
- Add `tests/docs/test_project_metrics_dashboard_spec.py` verifying that every panel title and concrete `last_over_time` query named by the spec exists in `k8s/devops/dashboards/project-metrics.json`, that no gauge requirement uses `[$__range]`, and that drift failures are caught.

## Capabilities
- `project-metrics-dashboard`: Align panel titles and `[1h]` PromQL queries in the spec with `k8s/devops/dashboards/project-metrics.json` and enforce alignment in tests.

## Impact
- `openspec/specs/project-metrics-dashboard/spec.md`
- `tests/docs/test_project_metrics_dashboard_spec.py`

## Feasibility
Confirmed against `k8s/devops/dashboards/project-metrics.json`, `openspec/specs/project-metrics-dashboard/spec.md`, and `tests/fixtures/dashboard_queries/project-metrics.yaml` on `origin/main` (`78bb16ddd`).

## Existing Tool Considered
Alternatives check returned `not-applicable`. Existing OpenSpec validation checks spec structure and `grafana dashboards lint` checks dashboard JSON independently; the small docs check in `tests/docs/test_project_metrics_dashboard_spec.py` bridges them without adding dependencies.

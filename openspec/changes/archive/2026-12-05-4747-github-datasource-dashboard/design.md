# Design

## Decisions
- Use datasource type and uid `grafana-github-datasource` for plugin targets and the `workflow` variable, matching cluster provisioning in `dan-petty/homelab`.
- Derive hidden `owner` and `repository` query variables from `$repo` via Prometheus label queries with capture-group regexes so the user keeps a single `Repository` dropdown (`$repo`).
- Source the `workflow` variable from `queryType: "Workflows"` with `key: "id"` and `field: "name"` (`multi: false`, `includeAll: false`) so `Workflow_Runs` passes a numeric workflow ID to GitHub without returning HTTP 404.
- Require `panel.timeFrom` of `7d` or less (`<= 604800` seconds via `parse_duration`) for `Workflow_Runs` targets in `src/devops_cli/grafana/linter.py`, using existing duration parsing rather than reimplementing one.
- Keep `devops_cli_project_stars` on Prometheus because `grafana-github-datasource` `Repositories` returns `forks` and `Stargazers` only returns star events inside the dashboard time range (`#8627` tracks current total stars).
- Add `workflow_runs: bool = True` and `milestones: bool = True` parameters to `collect_project_metrics_report` and pass `False` for both from `_run_metrics_adapter`, avoiding unnecessary `/actions/runs` and `/milestones` fetches in the background metrics row while keeping CLI output whole.

## Rejected alternatives
- **Keep snapshot Prometheus gauges**: keeps the 10-release cap, rounded histogram buckets, dynamic CI run names, and stale forks values.
- **Query `Stargazers` with a multi-year window for total stars**: returns event timestamps rather than current total star count and incurs unbounded API pagination.
- **Remove workflow run and milestone collection completely**: breaks `devops gh metrics` tables for CLI users.

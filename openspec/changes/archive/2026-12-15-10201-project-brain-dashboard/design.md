# Design

## Decisions
1. **Use `last_over_time(...[$__range])` on panel `id=2` (`k8s/devops/dashboards/project-brain.json:88`)**:
   - The dashboard default range is `now-7d` (`project-brain.json`), while scheduled `roadmap-brain` tasks run daily or weekly.
   - Using `$__range` matches the user-selected dashboard window and stays consistent with other range-aware panels in `k8s/devops/dashboards/`.
   - Live Prometheus verification showed bare instant lookup returned `0` series, whereas `last_over_time(...[7d])` returned `4` task series.
2. **Add `|= "devops_cli.roadmap.brain"` before `| json` on panel `id=27` (`k8s/devops/dashboards/project-brain.json:1182`)**:
   - Both `src/devops_cli/roadmap/brain_audit.py:28` and `src/devops_cli/roadmap/brain_upkeep.py:57` use logger name `"devops_cli.roadmap.brain"`.
   - Placing a substring line filter before `| json` lets Loki discard non-matching chunks and lines before JSON decoding while preserving exact `logger="devops_cli.roadmap.brain"` matching.

## Rejected alternatives
1. **Hard-coding `[7d]` instead of `[$__range]` on panel `id=2`**:
   - Rejected because Grafana's `$__range` already defaults to `7d` (`k8s/devops/dashboards/project-brain.json`, `time.from: "now-7d"`) and adapts automatically when an operator selects `now-30d` or `now-24h`.
2. **Filtering by container name on panel `id=27`**:
   - Rejected because brain audit logs can come from either the `roadmap-brain` CronWorkflow container or other `devops` pods running `devops_cli.roadmap.brain_audit`; `|= "devops_cli.roadmap.brain"` filters by logger string without coupling to container names (`src/devops_cli/roadmap/brain_audit.py:28`).

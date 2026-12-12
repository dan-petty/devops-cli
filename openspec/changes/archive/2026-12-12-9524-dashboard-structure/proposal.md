# Proposal: #9524

## Why
The dashboards of one repository folder have no common structure. On 2026-12-12, 11 dashboards of the folders `dan-petty/devops-cli` and `dan-petty/danielpetty.com` and the Roadmap Service dashboard of `Platform` had a refresh of `10s` (1 dashboard) or `1m`, the timezone `browser` (7) or `utc` (4), no description (7), and 0 to 3 hand-written links, each to one dashboard. The generated dashboards had no tag of their repository and no link. A reader of one dashboard could not reach the others of the folder.

## What Changes
- The linter gives a warning, for a dashboard that is not an upstream copy, when the refresh is faster than 1 minute, the timezone is not `utc`, the description is empty, the tags are empty, there is no `dashboards` link by tag, or a hand-written link names one dashboard.
- `ServiceSpec` takes the optional field `repo`. With it, the dashboard tags start with the repository and `slo`, and the dashboard has the one `dashboards` link by the repository tag. Without it, the output does not change.
- The 7 dashboards of `k8s/devops/dashboards/` get the structure. `docs/DESIGN.md` has the row "Dashboard folder".

## Capabilities
Modified: `grafana-dashboard-lint`, `service-dashboard-template`.

## Impact
The new findings are warnings, so the lint of `dan-petty/homelab` and `dan-petty/danielpetty.com` does not fail when they take the release. `ai-spend-telemetry` refreshes each minute, not each 10 seconds, so it sends fewer queries to Prometheus.

## Feasibility
`devops grafana dashboards lint k8s/devops/dashboards` gave 0 warnings before the rule and 32 with it, before the 7 files changed. After the change it gives 0. `devops grafana dashboards generate --check` of the homelab `services.toml` reports its 4 files as up to date, so a spec with no `repo` is unchanged.

## Existing Tool Considered
Grafana dashboard links by tag are a feature of Grafana itself, and the Grafana Foundation SDK has the `DashboardLink` builder, so the template uses both. No open linter checks this structure: `grafana/dashboard-linter` checks queries and variables, not the tags, the links or the refresh. The change is about 50 lines in the linter and 20 in the template.

# SLO panels for the pipeline dashboard

## Why

Closes #5918. The pipeline dashboard `k8s/devops/dashboards/roadmap-pipeline.json` has no SLO panel. No dashboard of this repository reads the `slo:*` recording rules that `src/devops_cli/prometheus/slo_rules.py` renders from the Sloth specs, so a person sees a spent error budget of the pipeline only when a ticket alert fires. The specs that the item waited on are done: #4709, #4758 and #4762.

## What Changes

- `roadmap-pipeline.json` gets two SLO blocks before the row `Roadmap Pipeline`, one for `service="roadmap-service", slo="rounds"` and one for `service="runner-jobs", slo="duration"`. Each block has a row, the four SLO tiles (target, SLI, budget left, burn rate now, each `w6 h4`), the burn-rate chart (`w12 h8`) and the budget chart (`w12 h8`).
- The panels come from the panel builders of the service dashboard template (`devops_cli.grafana.service_dashboard`), so they keep its colors, thresholds, page lines and units. A one-time script made them; the JSON is committed and maintained by hand like the other panels of the file.
- The `rounds` queries filter by `$repo` and show the worst row with `max`.
- The SLI and the budget left use the mean of the 1-hour error ratio over 28 days, `max(avg_over_time((x == x)[28d:1h]))`, so an hour with no run (0/0, NaN) adds no sample.
- The burn-rate chart draws the 1 h series against 13.44x, the 6 h series against 5.6x, and the 1x pace. The y axis starts at 0.
- `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` gets one case group for each SLO, which promtool evaluates.
- `tests/telemetry/test_telemetry_instruments.py` lets this dashboard read the `slo:*` series, and checks that each one is a series that a Sloth group records (`SLO_RECORD_NAMES`).
- The capability `roadmap-pipeline-dashboard` gains the requirement.

## Capabilities

- `roadmap-pipeline-dashboard`: SLO blocks of the two pipeline SLOs.

## Impact

A person sees the SLI, the budget and the burn rate of the pipeline rounds and the runner Jobs on the pipeline dashboard. The LLM gateway SLOs stay on the dashboard of the gateway. Live data comes after Argo CD syncs the dashboard: the panels read recorded series that the Prometheus rule groups already write.

## Feasibility

- The Sloth groups `slo-roadmap-service-rounds` and `slo-runner-jobs-duration` exist in `k8s/devops/monitoring/prometheus-rules-values.yaml` and record `slo:sli_error:ratio_rate{5m,30m,1h,2h,6h,1d,3d}`, `slo:objective:ratio`, `slo:error_budget:ratio` and `slo:time_period:days`.
- `uv run devops grafana dashboards lint k8s/devops/dashboards` reports 0 errors and 0 warnings, and promtool gives the expected values of each case.

## Existing Tool Considered

Grafana renders the panels, the Sloth rule names give the data, and the panel builders of the repository give the layout and colors. No code is added to `src`. A subquery over the 5-minute ratio (`[28d:5m]`) was the first form. promtool refuses it (it loads at most 10,000 samples), and the live cost of 8,064 steps for each series at each chart point is high, so the 1-hour ratio at a 1-hour step replaces it.

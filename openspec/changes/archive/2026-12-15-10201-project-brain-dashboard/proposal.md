# Proposal: #10201

## Why
Two panels on `Roadmap / Project Brain` (`k8s/devops/dashboards/project-brain.json`, UID `devops-project-brain`) have live query defects (#10201):

1. `Task time since last start or success` (`id=2`) evaluates bare `devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain", task=~"$task"}`. Because `roadmap-brain` runs on a schedule, the gauge ages out of Prometheus after 5 minutes, so the instant stat returns zero series between runs.
2. `Brain audit logs` (`id=27`) runs `{namespace="devops"} | json | logger="devops_cli.roadmap.brain"` over the 7-day default window without a line pre-filter, forcing Loki to JSON-parse every log line in namespace `devops`.

## What Changes
This change fits one pull request and edits two queries in `k8s/devops/dashboards/project-brain.json` (an observable monitoring manifest, so it carries a spec delta):

- Wrap `devops_cli_brain_task_last_success_timestamp_seconds` in `last_over_time(...[$__range])` on panel `id=2` (`Task time since last start or success`).
- Add `|= "devops_cli.roadmap.brain"` before `| json` on panel `id=27` (`Brain audit logs`).

## Capabilities
- `product-monitoring-content` (modified: adds requirements for `last_over_time` lookback on panel `id=2` and line pre-filtering on panel `id=27`).

## Impact
- `k8s/devops/dashboards/project-brain.json` only; no Python runtime code changes.
- Operators see elapsed task age across the full dashboard range between scheduled runs, and Loki skips JSON parsing on unrelated `devops` logs.

## Feasibility
Confirmed against live Grafana (`13.4.0`), Prometheus, and Loki on 2026-12-15:

- Bare instant PromQL `time() - max by (task) (devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain"})` returned `0` series.
- `time() - max by (task) (last_over_time(devops_cli_brain_task_last_success_timestamp_seconds{job="roadmap-brain"}[7d]))` returned `4` task series (`daily`, `consolidate`, `evaluate`, and the fourth upkeep task).
- `src/devops_cli/roadmap/brain_audit.py:28` and `src/devops_cli/roadmap/brain_upkeep.py:57` emit logs via `logging.getLogger("devops_cli.roadmap.brain")`, so every matching JSON line contains the literal substring `"devops_cli.roadmap.brain"`.

## Existing Tool Considered
PromQL `last_over_time` and LogQL line filter `|=` are native query features of Prometheus and Loki. No internal code is added or deleted.

# Proposal: #10030

## Why

Cluster-scheduled weekly project reviews skipped all 66 Prometheus facts and all Sloth SLOs because `k8s/devops/workflowtemplate-project-review.yaml` omitted `DEVOPS_CLI_PROMETHEUS_URL`, expired Loki and self-improvement reads on the oldest selected week because `due.py` stepped backward to the ISO Monday before `now - 30d`, and omitted the narrative because `run_review()` never invoked `generate_review_narrative()`.

## What Changes

- Set `DEVOPS_CLI_PROMETHEUS_URL: http://prometheus-server.monitoring.svc.cluster.local:9090` on both `due-review` and `version-review` containers in `k8s/devops/workflowtemplate-project-review.yaml` and document it in `docs/CLUSTER.md`.
- Advance the scan start in `src/devops_cli/roadmap/project_review/due.py` to the earliest ISO Monday at or after `scan_bound` (`_first_monday_at_or_after`) so default 30-day lookback windows stay within Prometheus and Loki 30-day retention.
- Call `generate_review_narrative()` inside `run_review()` in `src/devops_cli/roadmap/project_review/review.py` whenever an AI gateway, base URL, or cloud provider key is configured, degrading cleanly to `None` on `ConfigurationError` or when unconfigured.

## Capabilities

- `roadmap-project-review-schedule`: Prometheus URL wiring on the `project-review` WorkflowTemplate, retention-safe 30-day scan bound, and automatic narrative invocation in `run_review()`.

## Impact

- Scheduled cluster project reviews collect live Prometheus metrics, Sloth SLOs, in-retention Loki metrics, and validated narrative paragraphs.
- Offline unit tests with default unconfigured AI settings make zero model requests.

## Feasibility

Confirmed directly from live published `2026-W46/data.json`, `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/networkpolicy-project-review.yaml`, `src/devops_cli/roadmap/project_review/due.py`, and `src/devops_cli/roadmap/project_review/review.py`.

## Existing Tool Considered

Uses the existing Prometheus client, Sloth SLO evaluator, `NetworkPolicy project-review` (TCP 9090 to `monitoring`), and `generate_review_narrative()` already in `devops-cli`; no new library or tool is needed.

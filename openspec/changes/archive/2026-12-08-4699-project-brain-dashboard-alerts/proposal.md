# Proposal: #4699

## Why

No Grafana dashboard shows project brain metrics or Valkey instance health (`valkey-devops` and `valkey-roadmap`), and no Prometheus alert watches for late or failing brain upkeep tasks, elevated Valkey fallback shares, slow `brain-sync` runs, or undurable insights.

## What Changes

- Add `k8s/devops/dashboards/project-brain.json` (`uid: devops-project-brain`, `title: Roadmap / Project Brain`, 5 variables, 7 rows covering Health, Contents, Reads and GitHub, Valkey, Maintenance, Per item, and Audit Loki logs) with its dedicated `configMapGenerator` entry `grafana-project-brain-dashboard` in `k8s/devops/dashboards/kustomization.yaml`.
- Add a `Project Brain` dashboard link to `k8s/devops/dashboards/roadmap-pipeline.json`.
- Register `project-brain.json` in `_PURE_DEVOPS_CLI_DASHBOARDS` and add `_VALKEY_SERIES_DASHBOARDS` in `tests/telemetry/test_telemetry_instruments.py` so `redis_` exporter queries are allowed on `project-brain.json`.
- Add alert group `project-brain` (`BrainTaskLate`, `BrainTaskFailing`, `BrainValkeyFallback`, `BrainSyncLagHigh`, `BrainUndurable`) in `k8s/devops/monitoring/prometheus-rules-values.yaml`, unit cases in `tests/fixtures/prometheus_rules/project_brain_tests.yaml`, registration in `tests/prometheus/test_k8s_monitoring_alerting.py`, and runbook rows in `k8s/README.md`.

## Capabilities

- Operational Grafana dashboard for project brain upkeep, reads, references, Valkey health, and audit logs.
- Prometheus alerting and promtool rule coverage for project brain reliability.

## Impact

- Gives operators visibility into daily `brain-daily` upkeep, `valkey-roadmap`/`valkey-devops` state, and automated alerting on delayed sync or missing durable entries.

## Feasibility

Verified all referenced `devops_cli_brain_*`, `devops_cli_valkey_cache_errors_total`, `devops_cli_decision_point_total`, `devops_cli_embedding_cache_lookups_total`, `devops_cli_github_requests_total` instruments in `src/devops_cli/telemetry/instruments.py`, `valkey-roadmap` kustomization, and existing rule/dashboard test harnesses.

## Existing Tool Considered

Uses existing Grafana dashboard JSON, Prometheus/PromQL, Loki, Kustomize, and `promtool`. No new tool added. Cost estimate: dashboard JSON + alert group + promtool tests within one pull request.

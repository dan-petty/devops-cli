# Proposal: Alert on a held roadmap Service rollout (#9509)

## Why

A surge release of `roadmap-service` whose new pod waits at the start gate (ADR 0068) stays unready while the old pod remains available. Existing mixin alerts fire late (`progressDeadlineSeconds`) and name neither the start gate log line nor the sentinel runbook command.

## What Changes

- Add warning alert `RoadmapServiceStartGateHeld` (`for: 5m`) to the `roadmap-service` group in `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Add promtool rule unit test fixture `tests/fixtures/prometheus_rules/roadmap_start_gate_tests.yaml` and register it plus `kube_pod_status_ready` in `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Document `RoadmapServiceStartGateHeld` in the Alerting tables of `k8s/README.md` and `docs/CLUSTER.md`.

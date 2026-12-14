## ADDED Requirements

### Requirement: A held roadmap Service rollout alerts at five minutes
The `roadmap-service` rule group in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define warning alert `RoadmapServiceStartGateHeld` (`for: 5m`) firing when a `roadmap-service` pod has `kube_pod_status_ready{condition="false"} == 1` while Deployment `roadmap-service` has `kube_deployment_status_replicas_available > 0`. Its description SHALL name `The start gate of the Service waits` and `devops k8s valkey-roadmap-check --init-sentinel`.

#### Scenario: Held rollout pod fires at 6 minutes and ready or first-start pods stay quiet
- **WHEN** `promtool test rules tests/fixtures/prometheus_rules/roadmap_start_gate_tests.yaml` and `uv run pre-commit run pint --hook-stage manual --all-files` run
- **THEN** `RoadmapServiceStartGateHeld` is quiet at 4 minutes, fires at 6 minutes for the not-ready rollout pod with the start-gate log line and sentinel command in its description, stays quiet for ready pods and for a first start with zero available replicas, and passes `pint` with no problem

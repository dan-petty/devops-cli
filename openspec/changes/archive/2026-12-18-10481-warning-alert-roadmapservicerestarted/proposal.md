# Proposal: #10481

## Why

The warning alert `RoadmapServiceRestarted` fires when the `service` container of a `roadmap-service` pod restarts, but its annotations do not say why the container ended. An operator cannot tell an `OOMKilled` restart from an `Error` or `Completed` restart without reading the previous log. Issue #10481 reports this alert active for 24 minutes on 2026-12-17 after a restart of a `roadmap-service` pod. The alert is quiet at the start of this run, but the cause stays: each restart fires the same alert with no termination reason.

Cause: The `RoadmapServiceRestarted` rule selects only `kube_pod_container_status_restarts_total` and omits the `reason` label of `kube_pod_container_status_last_terminated_reason`, so the alert carries no termination reason of the restarted `service` container.

## What Changes

- In `k8s/devops/monitoring/prometheus-rules-values.yaml`, `RoadmapServiceRestarted` joins `kube_pod_container_status_restarts_total` with `kube_pod_container_status_last_terminated_reason` on `namespace`, `pod` and `container`, with `group_left (reason)`, and sets the `reason` annotation and label to that termination reason. The alert keeps firing for every restart of the `service` container with the same warning severity, `for: 0m` and selectors. When kube-state-metrics has no last terminated reason series for the container, the rule sets `reason` to `Unknown`, so no restart is hidden.
- `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` gets promtool cases for restarts with reason `OOMKilled`, `Error`, `Completed` and with no last terminated reason series (`Unknown`), and keeps the quiet cases for a normal pod and another namespace. `tests/prometheus/test_k8s_monitoring_alerting.py` lists `kube_pod_container_status_last_terminated_reason` in `SERVED_SERIES`, because a test refuses a product rule selector outside that set.
- `docs/CLUSTER.md` and `k8s/README.md` state that the alert sets the `reason` annotation from the last termination reason of the container, or `Unknown` when the series is absent.
- The alert is observable behavior of the monitoring stack, so the change carries a spec delta for the capability `roadmap-service-alerts`. No source code, setting, dependency or manifest outside the rule values changes.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: `RoadmapServiceRestarted` sets a `reason` label and annotation from `kube_pod_container_status_last_terminated_reason`, or `Unknown` when the series is absent, and keeps firing for every restart.

## Impact

- Rule: `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Tests and fixture: `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Documents: `docs/CLUSTER.md`, `k8s/README.md`.
- No new dependency, setting, code under `src/`, or network egress. Argo CD syncs the Prometheus Application with the new values file after merge.

## Feasibility

**Premise verdict:** holds

- The alert `RoadmapServiceRestarted` exists in the group `roadmap-service` at `k8s/devops/monitoring/prometheus-rules-values.yaml:184`. Its expression reads only `kube_pod_container_status_restarts_total` and its annotations at `:189-191` hold only `summary` and `description`. Its fixture case is at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:339-365`.
- `kube_pod_container_status_last_terminated_reason` is a kube-state-metrics series with a `reason` label. The repository already reads it in production in `src/devops_cli/roadmap/project_review/catalog.yaml:795-810`, and its series shape is pinned in `tests/roadmap/project_review/test_review_catalog.py:654-680`. `docs/guidelines/kubernetes.md:30` names the same series for `OOMKilled` kills of a long-running container.
- `promtool --version` prints `promtool, version 3.17.0 (branch: HEAD, revision: 09044a3c117f4690a75518ae0ef591a9c7181939)`. A scratch promtool fixture with the planned join and fallback expression ran with `promtool test rules` and printed `SUCCESS` for reasons `OOMKilled` and `Unknown` and stayed quiet with no restart. That probe confirms that promtool accepts the expression and the alert carries `reason` in its labels and annotations.
- No merged change names `RoadmapServiceRestarted` in the issue data, and the rule is present in this checkout on the default branch. The premise holds; the change touches one rule, its fixture, the served-series list and two documents, and fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-17 in issue #10481 gives verdict `none` and names no tool. The searches found general Kubernetes monitoring and Prometheus alerting libraries, not a tool that adds a termination reason to this rule. The existing stack already covers the need: kube-state-metrics serves `kube_pod_container_status_last_terminated_reason`, PromQL joins it to the restart count, and promtool checks and unit-tests the rule. The change builds no new code or dependency; it edits the existing rule and its fixture. Internal code deleted: none.

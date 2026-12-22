# Proposal: #11008

## Why

The warning alert `RoadmapServiceRestarted` fires when the `service` container of a `roadmap-service` pod restarts. Its expression counts restarts over 1 hour with `for: 0m`, so one restart holds the alert active for about 1 hour. Issue #11008 reports this alert active for 23 minutes on 2026-12-22 after the restart count increased by 1, past the 15-minute incident threshold, which opened an incident. The alert is quiet at the start of this run, but the cause stays: one restart holds the alert for an hour.

Cause: The `RoadmapServiceRestarted` expression at `k8s/devops/monitoring/prometheus-rules-values.yaml:179` and `:186` uses a 1-hour `increase` window, so one restart keeps the alert active for about an hour and crosses the 15-minute incident threshold.

## What Changes

- In `k8s/devops/monitoring/prometheus-rules-values.yaml`, `RoadmapServiceRestarted` uses a 10-minute `increase` window in both branches of its expression and keeps `for: 0m`, severity `warning` and its selectors. Its description annotation says `in the last 10 minutes`. A single restart fires the alert, and the alert resolves 10 minutes after the restart, before the 15-minute incident threshold.
- `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` evaluates the restart case at 1 minute and 11 minutes after one counter increment: the alert fires at 1 minute with the 10-minute description and resolves at 11 minutes. The four termination reasons and the quiet cases stay.
- `docs/CLUSTER.md` states in the `RoadmapServiceRestarted` row that the `service` container restarted in the last 10 minutes.
- The alert is observable behavior of the monitoring stack, so the change carries a spec delta for the capability `roadmap-service-alerts`. No source code, setting, dependency or manifest outside the rule values changes.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: `RoadmapServiceRestarted` uses a 10-minute increase window, keeps `for: 0m`, and states the 10-minute window in its description annotation.

## Impact

- Rule: `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Fixture: `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`.
- Document: `docs/CLUSTER.md`.
- No new dependency, setting, code under `src/`, or network egress. Argo CD syncs the Prometheus Application with the new values file after merge.

## Feasibility

**Premise verdict:** holds

- The alert `RoadmapServiceRestarted` exists in the group `roadmap-service` at `k8s/devops/monitoring/prometheus-rules-values.yaml:176`. Both branches at `:179` and `:186` use `increase(...[1h])`, the rule has `for: 0m` at `:192`, and its description at `:198` says `in the last hour`. Its fixture case is at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:290-357`, and `docs/CLUSTER.md:161` and `openspec/specs/roadmap-service-alerts/spec.md:82` also say `in the last hour`.
- The issue reports the alert active for 23 minutes after the restart count increased by 1, and the incident trigger is 15 minutes. One restart therefore holds the alert past the threshold with the 1-hour window.
- `promtool --version` prints `promtool, version 3.17.0 (branch: HEAD, revision: 09044a3c117f4690a75518ae0ef591a9c7181939)`. A scratch copy of the rule with `[10m]` and the 10-minute description, and a scratch fixture with an increment at minute 60 and evaluations at minutes 61 and 71, ran `promtool test rules` and printed `SUCCESS`. That probe confirms the alert fires at 1 minute and resolves at 11 minutes.
- No merged change names `RoadmapServiceRestarted` in the issue data, and the rule is present in this checkout on the default branch. The change touches one rule, its fixture and one document, and fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-22 in issue #11008 gives verdict `none` and names no tool. The project already runs Prometheus, Alertmanager and Grafana, and `promtool` checks and unit-tests the rule at `tests/prometheus/test_k8s_monitoring_alerting.py:806`. The change edits the existing rule and its fixture and adds no tool or dependency. Internal code deleted: none.

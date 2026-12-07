# Load the person cause inflow alert rule

## Why

Closes #8970. The alert `RoadmapPersonCauseInflowHigh` (#2968) never runs. It is a `PrometheusRule` object in `k8s/devops/alerts/inbox.yaml`. No kustomization lists the file, and the cluster has the CRD but no prometheus-operator, so nothing reads the object. The Prometheus server of the platform reads rules from the `serverFiles` files and from labelled ConfigMaps only. `kubectl get prometheusrules -A` found no object on 2026-12-06. The product rule file has no rule on `devops_cli_roadmap_person_cause_inflow_total`, so no alert tells a person when the inflow goes above the daily cap of 24 items.

## What Changes

- The group `roadmap-person-cause` with the alert `RoadmapPersonCauseInflowHigh` moves into `k8s/devops/monitoring/prometheus-rules-values.yaml`, under `serverFiles.devops_cli_alerting_rules.yml`, with its `severity: warning`, the cap of 24 and the annotations. The job matcher is `job=~"roadmap-service|roadmap-.+"`, as the recording rules use, so the rule holds when the row work moves into `roadmap-<row>` pods.
- A promtool file `tests/fixtures/prometheus_rules/roadmap_person_cause_tests.yaml` fires the alert at 25 items in 24 hours, adds the repositories and causes, counts a `roadmap-refine` pod, and stays quiet at 24 items and for a series of another job. The group joins `RULE_GROUP_TESTS`, and the counter joins `SERVED_SERIES`.
- `k8s/README.md` gets the Alerting row and loses the `alerts/` entry of its tree. `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/inbox.md` name the new place.
- `k8s/devops/alerts/inbox.yaml` and the folder go.
- The capability `product-monitoring-content` gains the requirement.

## Capabilities

- `product-monitoring-content`: the person cause inflow alert is a rule of the product file.

## Impact

Prometheus loads the alert once the `prometheus` Application reads a release with this change. The cap and the severity do not change.

## Feasibility

`uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` passes with the promtool file, the Alerting table test and the budget test. The check after the release is `kubectl -n monitoring get configmap prometheus-server -o jsonpath='{.data.devops_cli_alerting_rules\.yml}' | grep -c 'alert: RoadmapPersonCauseInflowHigh'`, which an agent runs after the release.

## Existing Tool Considered

The `serverFiles` key of the prometheus-community/prometheus chart already loads all product alerts, and `promtool test rules` tests the rule. An operator for one rule was rejected, and so was a ConfigMap with the label `prometheus-rule: "true"`, because the product rule file holds each `devops_cli_` group. No tool is added.

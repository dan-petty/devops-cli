# Tasks

## 1. The alert window and description name 10 minutes (behavior)

- [x] 1.1 Update the restart case at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:290-357` so one increment at minute 60 fires `RoadmapServiceRestarted` at `61m` with the four termination reasons and the description `in the last 10 minutes`, and has no alert at `71m`; keep the quiet pod and the other namespace.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule` fails on the base because the rule uses the 1-hour window and the `in the last hour` description
- [x] 1.2 Change both `increase(...[1h])` windows of `RoadmapServiceRestarted` at `k8s/devops/monitoring/prometheus-rules-values.yaml:179` and `:186` to `[10m]`, keep `for: 0m`, severity `warning`, the selectors, the `reason` join and the `Unknown` fallback, and change the description at `:198` to `in the last 10 minutes`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. The alert document states the 10-minute window (documents)

- [x] 2.1 Update the `RoadmapServiceRestarted` row of the Alerts table at `docs/CLUSTER.md:161` to say the `service` container restarted in the last 10 minutes.
  - Verification: `$ uv run devops docs check`

## 3. Validate the change and the repository rules (other)

- [x] 3.1 Run the repository checks over the changed rule, fixture and document, and validate the OpenSpec change and specs.
  - Verification: `$ openspec validate 11008-warning-alert-roadmapservicerestarted --strict`
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 11008-warning-alert-roadmapservicerestarted`.
- Pending an agent: after the merge and the next Argo CD sync of the Prometheus Application, run `kubectl get configmaps -A --field-selector metadata.name=prometheus-server -o yaml | grep -c 'container="service"}\[10m\]'` and post the count in one comment on the issue; it must print 1 or more, the new window of `RoadmapServiceRestarted` in the live rule file.

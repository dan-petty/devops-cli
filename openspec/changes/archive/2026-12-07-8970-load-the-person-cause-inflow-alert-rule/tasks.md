# Tasks

## 1. The rule (behavior)

- [x] 1.1 Write the promtool file `tests/fixtures/prometheus_rules/roadmap_person_cause_tests.yaml`, add the group to `RULE_GROUP_TESTS` and the counter to `SERVED_SERIES`.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [x] 1.2 Add the group `roadmap-person-cause` to the product rule file and delete `k8s/devops/alerts/`.
  - Verification: `$ test ! -e k8s/devops/alerts && grep -c 'alert: RoadmapPersonCauseInflowHigh' k8s/devops/monitoring/prometheus-rules-values.yaml`

## 2. The documents (documents)

- [x] 2.1 Add the Alerting row to `k8s/README.md` and name the new place in `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/inbox.md`.
  - Verification: `$ uv run devops docs check && ! grep -rn 'inbox\.yaml' docs k8s src`
- [x] 2.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 8970-load-the-person-cause-inflow-alert-rule --strict`

Pending an agent after the release: run `kubectl -n monitoring get configmap prometheus-server -o jsonpath='{.data.devops_cli_alerting_rules\.yml}' | grep -c 'alert: RoadmapPersonCauseInflowHigh'`, expect `1`, and comment the result on #8970.

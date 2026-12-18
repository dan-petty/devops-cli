# Tasks

## 1. The alert includes the termination reason (behavior)

- [x] 1.1 Write the failing promtool cases in `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` and the served-series entry in `tests/prometheus/test_k8s_monitoring_alerting.py`. Add one case each for a `service` container restart with `kube_pod_container_status_last_terminated_reason` reason `OOMKilled`, `Error` and `Completed`, and one case with no last terminated reason series; each case asserts that `RoadmapServiceRestarted` fires with `reason` in `exp_labels` and in `exp_annotations` as `OOMKilled`, `Error`, `Completed` and `Unknown`, and keeps the quiet cases for no restart and another namespace. Update the existing restart case at lines 339-365 to include a last terminated reason series and the expected `reason`. Add `kube_pod_container_status_last_terminated_reason` to `SERVED_SERIES` beside the other kube-state-metrics entries with a comment naming the restarted `service` container (#10481). Keep the inputs within the promtool rounds budget.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` fails on the base for the missing `reason` annotation and the unserved selector
- [x] 1.2 Change the `RoadmapServiceRestarted` rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` to the expression and `reason: '{{ $labels.reason }}'` annotation of design D1 and D2, keeping the alert name, `for: 0m`, severity `warning`, selectors, summary and description. Add a comment above the rule that states that the join adds the last termination reason and falls back to `Unknown` when kube-state-metrics has no last terminated reason series (#10481).
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. The documents state the reason annotation (documents)

- [x] 2.1 Update the `RoadmapServiceRestarted` row of the Alerts table in `docs/CLUSTER.md` (line 159) and the Alerting table row in `k8s/README.md` (line 352) that lists `RoadmapServiceRestarted`: the alert sets the `reason` annotation to the last termination reason of the `service` container from `kube_pod_container_status_last_terminated_reason`, or `Unknown` when the series is absent, and the operator reads that annotation first.
  - Verification: `$ uv run devops docs check`

## 3. Validate the change and the repository rules (other)

- [x] 3.1 Run the repository checks over the changed rule, fixture and documents, and validate the OpenSpec change and specs.
  - Verification: `$ uv run devops openspec validate --all --strict`
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10481-warning-alert-roadmapservicerestarted`.
- Pending an agent: after the merge and the next Argo CD sync of the Prometheus Application, run `kubectl get configmaps -A --field-selector metadata.name=prometheus-server -o yaml | grep -c 'kube_pod_container_status_last_terminated_reason'` and post the count in one comment on the issue; it must print 1 or more, the new selector of `RoadmapServiceRestarted` in the live rule file.

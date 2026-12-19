# Tasks

## 1. The rule fires after 30 minutes (behavior)

Kind: behavior. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [ ] 1.1 Change the Pending cases of `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml` as design D3 gives them: the header comment names 30 minutes; the fire case `A Pending count above 0 for 30 minutes fires ArgoWorkflowPendingTooLong` holds Pending `0x5 2x60` and Running `1x70`, with `exp_alerts: []` at `eval_time: 25m` and the alert with the 30-minute summary and description at `eval_time: 45m`; the new case `A Pending count above 0 for 15 minutes does not fire ArgoWorkflowPendingTooLong` holds `0x2 1x15 0x30` with `exp_alerts: []` at `eval_time: 16m` and `45m`; the cleared case is renamed `A Pending count that falls to 0 within 30 minutes does not fire ArgoWorkflowPendingTooLong`. Keep the `ArgoWorkflowFailed` and `GitHubSettingsDriftFailed` cases. On the base, the fire case fails: the 15-minute rule fires at `eval_time: 25m` and its annotations name 15 minutes.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (fails before 1.2, passes after)
- [ ] 1.2 Change only `ArgoWorkflowPendingTooLong` in `k8s/devops/monitoring/prometheus-rules-values.yaml` (lines 839-846) as design D1 and D2 give it: `for: 30m`, `summary` and `description` with 30 minutes, and the comment above the rule. Keep the alert name, the expression, `severity: warning` and the other rules of the group.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. The Alerting table states 30 minutes (documents)

Kind: documents. Reads: `k8s/README.md`, `openspec/changes/10732-warning-alert-argoworkflowpendingtoolong/specs/argo-workflow-alerts/spec.md`. Changes: `k8s/README.md`.

- [ ] 2.1 Update the `ArgoWorkflowPendingTooLong` row of the Alerting table in `k8s/README.md` (line 330) as design D4 gives it: `for 30 minutes` in the description cell, `30m` in the `For` cell, and the `Do this` cell unchanged.
  - Verification: `$ git grep -nE 'ArgoWorkflowPendingTooLong.*Pending for 30 minutes.*\| 30m \|' -- k8s/README.md`
  - Verification: `$ uv run devops docs check`

## 3. Validate the change and the repository rules (other)

Kind: other. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, `k8s/README.md`, `openspec/changes/10732-warning-alert-argoworkflowpendingtoolong/specs/argo-workflow-alerts/spec.md`. Changes: none.

- [ ] 3.1 Run the monitoring rule tests, the rule linter, the docs check and the OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run devops openspec validate 10732-warning-alert-argoworkflowpendingtoolong --strict`
  - Verification: `$ openspec validate --all --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10732-warning-alert-argoworkflowpendingtoolong`.
- Pending an agent: after the release that holds this change is deployed, and before the Prometheus data retention window ends, run `kubectl -n monitoring get prometheusrule -o yaml` and read the `ArgoWorkflowPendingTooLong` rule. Post in one comment on #10732 the `for` value and the annotations; the rule must show a `for` of 30 minutes and annotations that name 30 minutes.

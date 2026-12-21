# Tasks

## 1. The rule fires only when lock takes stop (behavior)

Kind: behavior. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [x] 1.1 Replace the Pending cases of `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml` with the four cases of design D3. On the base, the case of a queue that moves fails: the old rule fires on the Pending count alone.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (fails before 1.2, passes after)
- [x] 1.2 Change `ArgoWorkflowPendingTooLong` in `k8s/devops/monitoring/prometheus-rules-values.yaml` as design D1 and D2 give it. Keep the alert name, `for: 15m`, `severity: warning` and the other rules of the group.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. The Alerting table states the new condition (documents)

Kind: documents. Reads: `k8s/README.md`. Changes: `k8s/README.md`.

- [x] 2.1 Update the `ArgoWorkflowPendingTooLong` row of the Alerting table in `k8s/README.md`: the condition with `argo_workflows_locks_taken_total`, `15m` in the `For` cell, and a `Do this` step that reads the message of each Pending Workflow and the logs of the lock holder.
  - Verification: `$ git grep -n 'ArgoWorkflowPendingTooLong.*argo_workflows_locks_taken_total' -- k8s/README.md`
  - Verification: `$ uv run devops docs check`

## 3. Validate the change and the repository rules (other)

Kind: other. Reads: the changed files. Changes: none.

- [x] 3.1 Run the monitoring rule tests, the rule linter, the docs check and the OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ openspec validate --all --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request: `uv run devops openspec archive 10732-warning-alert-argoworkflowpendingtoolong`.
- Pending an agent: after the release that holds this change is deployed, run `kubectl -n monitoring get prometheusrule -o yaml` and read the `ArgoWorkflowPendingTooLong` rule. Post in one comment on #10732 the expression and whether `ALERTS{alertname="ArgoWorkflowPendingTooLong"}` fired during the next intake queue.

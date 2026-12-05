## MODIFIED Requirements

### Requirement: Daily reconciliation CronJob
A CronJob MUST run `ai spend reconcile-openrouter` once each day in namespace `devops`.

#### Scenario: The rendered CronJob has the schedule, the args and the label
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates the rendered devops manifests.
- **THEN** The check passes and the CronJob `openrouter-reconcile` has a daily schedule, the args `ai spend reconcile-openrouter`, the variable `DEVOPS_CLI_PROMETHEUS_URL` set to `http://prometheus-server.monitoring.svc.cluster.local:9090`, and the pod label `app.kubernetes.io/name: openrouter-reconcile`.

### Requirement: Reconciliation alert
A Prometheus rule MUST alert when the daily reconciliation Job fails.

#### Scenario: The rule selects the failed Job
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates the rendered monitoring rules.
- **THEN** The check passes and the rule expression selects `kube_job_status_failed` of the Job `openrouter-reconcile`.

### Requirement: Egress to Prometheus
The `devops` egress rule MUST allow TCP 9090 to `monitoring` for the pods that carry the label `app.kubernetes.io/name: openrouter-reconcile` only.

#### Scenario: The egress rule selects the reconciliation pods
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates the rendered network policies.
- **THEN** The check passes and the `devops` egress rule that names `monitoring` on port 9090 selects the pod label `app.kubernetes.io/name: openrouter-reconcile` and no other pod.

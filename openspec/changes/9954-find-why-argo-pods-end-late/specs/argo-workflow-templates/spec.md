## ADDED Requirements

### Requirement: Join pod checks for late pods with read-only access
WorkflowTemplate `branch-gate` SHALL use ServiceAccount `branch-gate` with a namespaced read-only Role for `pods`, `pods/log` and `events`, and SHALL run `devops k8s argo-late-pod-check` for its Workflow in the join pod before the Workflow completes; a late pod SHALL fail the gate. The WorkflowTemplate SHALL keep `automountServiceAccountToken: false`, and only the join pod SHALL mount a projected token.

#### Scenario: Workflow and RBAC manifest validation
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** the three hooks exit 0; kube-linter accepts the rendered `k8s/devops` base with `k8s/devops/rbac-branch-gate.yaml`, and argo lint accepts `k8s/devops/workflowtemplate-branch-gate.yaml`.

### Requirement: Pending an agent after the release
An agent SHALL name the cause from one new late pod with its pod events and container times.

#### Scenario: Post-release live read
- **WHEN** Pending an agent after the release: after the next branch-gate run that reports a late pod, run `devops k8s argo-late-pod-check --namespace devops --workflow <workflow>` earliest 1 min and latest 45 min after the run ends, within the 1 h Workflow TTL.
- **THEN** the command prints the pod events, main container start and finish times, summary time and delay for a late pod, and the agent records the cause in the issue.
